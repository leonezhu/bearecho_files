#!/usr/bin/env python3
"""check_articles.py — bearecho_files 提交闸门（2026-12-04）

背景: 翻译链/合成链历史废品（回退读英文/叠词/配对错位）多次漏网上线。
本脚本挂 pre-commit, 对 staged 的 articles/*.json 做机械四关:
  1. 文本关: yue 朗读句必须含粤字（回退读英文=废品）
  2. voice 关: yue voice 必须 zh-HK-*
  3. 口语关: 粤文叠词检测（CJK 限定）
  4. 朗读关: wav 时长 ≈ 粤文句数×8.6s, 超 1.6 倍=有额外内容被朗读（[]行/配对错位）
豁免: 仅检查新增/修改的 article json; 音频文件不检内容。
退出: 0=通过 1=有废品
"""
import glob
import json
import re
import subprocess
import sys

YUE_CHARS = "嘅咗喺係唔搵嗰陣啦哋嘢乜睇聽講冇"
SEC_PER_SENT = 8.6
FAIL_DIR = "articles"
DUP = re.compile(r"(\S{2,4})\1")


def staged_articles():
    out = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
                         capture_output=True, text=True).stdout
    return [l.strip() for l in out.splitlines() if l.strip().startswith(FAIL_DIR) and l.strip().endswith(".json")]


def ffprobe_duration(path):
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", path], capture_output=True, text=True)
        return float(r.stdout.strip())
    except Exception:
        return None


def check(f):
    errs = []
    d = json.load(open(f, encoding="utf-8"))
    lv = d.get("language_versions", {})
    for lang, v in lv.items():
        voice = v.get("voice", "")
        sents = [s for s in (v.get("sentences") or []) if (s.get("text") or "").strip()]
        read = [s for s in sents if s.get("start_time") != s.get("end_time")]
        if not read:
            continue
        all_text = "".join(s["text"] for s in read)

        if lang == "yue":
            if not voice.startswith("zh-HK"):
                errs.append(f"{f} [{lang}] voice关: voice={voice} 非 zh-HK-*")
            first = read[0]["text"]
            if not any(c in first for c in YUE_CHARS):
                errs.append(f"{f} [{lang}] 文本关: 首朗读句无粤字(疑似回退读原文): {first[:50]}")
            for m in DUP.finditer(all_text):
                if re.search(r"[\u4e00-\u9fff]", m.group(0)):
                    errs.append(f"{f} [{lang}] 口语关: 叠词 {m.group(0)!r}")

        # 朗读关: 粤语/中文条音频时长检查
        if lang in ("yue", "zh"):
            n_cjk = len([s for s in read if any(c in s["text"] for c in YUE_CHARS) or re.search(r"[\u4e00-\u9fff]", s["text"])])
            rel = v.get("audio_rel_path", "").lstrip("/")
            dur = ffprobe_duration(rel) if rel else None
            if dur and n_cjk:
                if dur > n_cjk * SEC_PER_SENT * 1.6:
                    errs.append(f"{f} [{lang}] 朗读关: wav={dur:.0f}s 但粤文句仅{n_cjk}句(预期≈{n_cjk*SEC_PER_SENT:.0f}s)——有额外内容被朗读")
    return errs


def main():
    files = staged_articles()
    if not files:
        return 0
    errors = []
    for f in files:
        try:
            errors.extend(check(f))
        except Exception as e:
            errors.append(f"{f} 解析失败: {e}")
    if errors:
        print("❌ bearecho 素材门禁拦截:")
        for e in errors:
            print(f"   {e}")
        print("   修复: 重建素材或 git reset; 判定线见 bearecho-tts skill Review Gate")
        return 1
    print(f"✅ 素材四关通过 ({len(files)} 篇)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
