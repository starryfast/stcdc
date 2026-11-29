# -*- coding: utf-8 -*-
"""训练守护进程：边训练边跑，负责四件事。

1. 防休眠 —— SetThreadExecutionState 阻止系统进入睡眠（允许关屏省电）
2. 监控内存 —— 定期采样训练进程 RSS 与系统可用内存
3. 内存优化 —— 仅在可用内存低于阈值时对训练进程 trim 工作集
4. 进度播报 —— 解析 train.log，报告 loss 与 ETA，训练结束自动退出

用法：
  python scripts/watch_train.py                       # 守护默认训练进程
  python scripts/watch_train.py --interval 30         # 30 秒采样一次
  python scripts/watch_train.py --no-awake            # 不阻止休眠
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_PATH = ROOT / "train.log"
MON_PATH = ROOT / "monitor.jsonl"

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

PROCESS_SET_QUOTA = 0x0100
PROCESS_QUERY_INFORMATION = 0x0400


def ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def say(msg: str) -> None:
    print(f"[{ts()}] {msg}", flush=True)


class Awake:
    """阻止系统休眠。退出时恢复。"""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k32.SetThreadExecutionState.argtypes = [wt.DWORD]
        self.k32.SetThreadExecutionState.restype = wt.DWORD

    def hold(self) -> bool:
        if not self.enabled:
            return False
        # 只要求系统不睡，不强制屏幕常亮（省电，且不影响训练）
        r = self.k32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        return bool(r)

    def release(self) -> None:
        if self.enabled:
            self.k32.SetThreadExecutionState(ES_CONTINUOUS)


def find_train_proc():
    """按命令行匹配训练进程。"""
    try:
        import psutil
    except ImportError:
        return None
    cands = []
    for p in psutil.process_iter(["pid", "name", "cmdline", "memory_info"]):
        try:
            name = (p.info["name"] or "").lower()
            if "python" not in name:
                continue
            cmd = " ".join(p.info["cmdline"] or [])
            # 必须是脚本路径形式，排除 `python -c "...train_qlora..."` 这类查询命令
            if "train_qlora.py" not in cmd:
                continue
            if " -c " in cmd:
                continue
            if "watch_train" in cmd:
                continue
            cands.append(p)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    # 包装进程和真身可能同时存在，取内存占用最大的那个
    if not cands:
        return None
    return max(cands, key=lambda p: p.info["memory_info"].rss)


def trim_proc(proc) -> tuple[int, int]:
    """对目标进程 trim 工作集，返回 (before_mb, after_mb)。"""
    import psutil
    before = proc.memory_info().rss // 1048576
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        k32.OpenProcess.restype = wt.HANDLE
        k32.SetProcessWorkingSetSize.argtypes = [wt.HANDLE, ctypes.c_size_t, ctypes.c_size_t]
        h = k32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION, False, proc.pid)
        if h:
            k32.SetProcessWorkingSetSize(h, ctypes.c_size_t(-1), ctypes.c_size_t(-1))
            k32.CloseHandle(h)
    except Exception:
        pass
    time.sleep(1.0)
    try:
        after = proc.memory_info().rss // 1048576
    except Exception:
        after = before
    return before, after


STEP_RE = re.compile(r"step (\d+)/(\d+) loss ([\d.]+).*?([\d.]+)s/step eta ([\d.]+)min")


def read_progress(log_path: Path | None = None) -> dict:
    """从训练日志抓最后一行 step 记录。"""
    path = log_path or LOG_PATH
    if not path.exists():
        return {}
    try:
        text = path.read_text(encoding="utf-8", errors="ignore").replace("\r", "\n")
    except Exception:
        return {}
    last = {}
    for m in STEP_RE.finditer(text):
        last = {
            "step": int(m.group(1)),
            "total": int(m.group(2)),
            "loss": float(m.group(3)),
            "sec_per_step": float(m.group(4)),
            "eta_min": float(m.group(5)),
        }
    if "完成：" in text:
        last["done"] = True
    if "Traceback" in text or "RuntimeError" in text:
        last["error"] = True
    return last


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=float, default=30.0)
    ap.add_argument("--no-awake", action="store_true")
    ap.add_argument("--trim-at", type=float, default=85.0, help="系统内存占用超过该百分比才 trim")
    ap.add_argument("--max-minutes", type=float, default=120.0)
    ap.add_argument("--log", default=None, help="训练日志路径，默认 train.log")
    args = ap.parse_args()

    try:
        import psutil
    except ImportError:
        say("缺少 psutil，请先 pip install psutil")
        return 2

    awake = Awake(not args.no_awake)
    held = awake.hold()
    say(f"守护启动 | 防休眠 {'已开启' if held else '关闭'} | 采样 {args.interval}s | "
        f"trim 阈值 {args.trim_at}%")

    t0 = time.time()
    last_report = 0.0
    last_step = -1
    n_trim = 0
    last_trim = 0.0
    warned = False
    peak_rss = 0
    min_avail = 10**9
    mon = MON_PATH.open("a", encoding="utf-8")

    try:
        while True:
            if (time.time() - t0) / 60 > args.max_minutes:
                say(f"超过 {args.max_minutes:.0f} 分钟，守护退出")
                break

            proc = find_train_proc()
            prog = read_progress(Path(args.log) if args.log else None)

            if proc is None:
                waited = time.time() - t0
                if waited < 120:
                    say(f"等待训练进程启动（已等 {waited:.0f}s）")
                    time.sleep(args.interval)
                    continue
                if prog.get("done"):
                    say("训练进程已结束（日志显示完成）")
                elif prog.get("error"):
                    say("训练进程已退出，且日志有异常，请查看 train.log")
                else:
                    say("未找到训练进程，守护退出")
                break

            try:
                with proc.oneshot():
                    rss = proc.memory_info().rss // 1048576
                    cpu = proc.cpu_percent(interval=None)
                vm = psutil.virtual_memory()
            except psutil.NoSuchProcess:
                say("训练进程消失，守护退出")
                break

            peak_rss = max(peak_rss, rss)
            min_avail = min(min_avail, vm.available // 1048576)

            rec = {
                "t": datetime.now().isoformat(timespec="seconds"),
                "pid": proc.pid,
                "rss_mb": rss,
                "cpu_pct": round(cpu, 1),
                "sys_pct": vm.percent,
                "avail_mb": vm.available // 1048576,
                **prog,
            }
            mon.write(json.dumps(rec, ensure_ascii=False) + "\n")
            mon.flush()

            # 绝不 trim 训练进程。
            # PyTorch 的权重页一旦被换出，下一次前向要从磁盘重新读 4.5GB，
            # 实测会把单步耗时从 69s 拉到十几分钟——这是负优化，不是优化。
            # 因此只在极端压力下告警，让人决定要不要关别的程序。
            if vm.percent >= args.trim_at:
                if not warned:
                    say(f"[warn] 系统内存 {vm.percent}%（可用 {vm.available//1048576}MB），"
                        f"已接近上限。建议手动关闭浏览器等占内存程序；"
                        f"守护不会 trim 训练进程，因为那会让训练重新读盘，反而更慢。")
                    warned = True
            elif vm.percent < args.trim_at - 5:
                warned = False

            # 每 2 分钟或每步变化时播报
            now = time.time()
            if now - last_report >= 120 or prog.get("step", -1) != last_step:
                last_report = now
                last_step = prog.get("step", -1)
                if prog:
                    say(f"步 {prog['step']}/{prog['total']} | loss {prog['loss']:.4f} | "
                        f"{prog['sec_per_step']:.0f}s/步 | 剩余 {prog['eta_min']:.0f}min | "
                        f"RSS {rss}MB | 系统 {vm.percent}% 可用 {vm.available//1048576}MB | CPU {cpu:.0f}%")
                else:
                    say(f"等待首步 | RSS {rss}MB | 系统 {vm.percent}% | CPU {cpu:.0f}%")

            awake.hold()   # 每轮重申一次，防止被其他程序重置
            time.sleep(args.interval)

    except KeyboardInterrupt:
        say("收到中断")
    finally:
        awake.release()
        mon.close()
        say(f"汇总 | 峰值 RSS {peak_rss}MB | 最低可用 {min_avail}MB | trim {n_trim} 次 | 监控写 {MON_PATH.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
