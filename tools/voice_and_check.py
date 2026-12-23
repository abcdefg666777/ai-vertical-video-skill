r"""AI Vertical Video Skill — IndexTTS 2.5.0 Voice Synthesis & Whisper QA Tool (tools/voice_and_check.py)

包含两个子命令（Workspace-isolated, strictly NO BGM）：
1. synth  (需用 IndexTTS 2.5.0 Python venv 运行):
   - 锁定 IndexTTS 2.5.0 + 本号原版参考音色 assets/voice/ref_prosody_16k.wav
   - 默认走 CPU 防换页模式（本机 GTX 1650 4GB 显存跑 fp32 会触发共享内存换页反而慢 10+ 倍）
   - 按句分批合成，支持 --only 单句重配与原生 <文字|发音> 精准纠音（如 <行|XING2>）
   - prosody_trim 完整保留 <380ms 自然顿挫，输出干净人声 WAV（22050Hz）与每句起止时间
2. check  (用系统 python + faster-whisper Python env 运行):
   - 用本地 faster-whisper-base 对成品 WAV 做词级对齐与逐句核验
   - 专项扫描所有英文词、缩写、数字与多音字读音偏差并标红告警
   - 导出每帧 RMS 声浪包络与词级时间戳 JSON
"""

import argparse
import json
import os
import re
import sys
import wave
from difflib import SequenceMatcher
from typing import List

import numpy as np

BASE_DIR = os.path.abspath(os.environ.get("VIDEO_WORKSPACE_DIR", os.getcwd()))
TMP_DIR = os.path.join(BASE_DIR, ".tmp")
REF_WAV = os.environ.get("VOICE_REF_WAV", os.path.join(BASE_DIR, "assets", "voice", "ref_prosody_16k.wav"))
REF_TEXT = (
    "这里说的AI剪辑，不是剪辑软件里一键成片的那种，"
    "是让Claude Code、Codex这类会写代码的AI，读你的素材，自己写程序把视频剪出来。"
)

os.makedirs(TMP_DIR, exist_ok=True)
os.environ["TEMP"] = TMP_DIR
os.environ["TMP"] = TMP_DIR
os.environ["HF_HOME"] = os.path.join(TMP_DIR, "hf_cache")


def strip_markup(text: str) -> str:
    text = re.sub(r"<([^|>\n]+)\|[^>\n]+>", r"\1", text)
    text = re.sub(r"</?strong>", "", text)
    text = re.sub(r"\[[a-z_]+\]", "", text)
    return text.strip()


def clean_for_indextts(text: str) -> str:
    """保留 IndexTTS 2.5 原生 <文字|发音> 标注，清理旧 CosyVoice2 的 <strong>/[quick_breath] 标记。"""
    text = re.sub(r"</?strong>", "", text)
    text = re.sub(r"\[[a-z_]+\]", "，", text)
    return text.strip()


def prosody_trim(wav: np.ndarray, sr: int, max_dead_ms: int = 380, cap_ms: int = 230) -> np.ndarray:
    """纯 numpy 实现（免除 librosa/numba JIT 卡顿）：首尾静音裁边 + 完整保留 <380ms 自然顿挫，仅把 >380ms 异常死静收至 230ms。"""
    hop = int(sr * 0.010)
    n_all = len(wav) // hop
    if n_all < 10:
        return wav.astype(np.float32)
    rms_all = np.array([np.sqrt(np.mean(wav[i * hop : (i + 1) * hop] ** 2)) for i in range(n_all)])
    edge_thr = max(float(np.max(rms_all)) * 0.025, 1e-4)  # 约 -32dB
    nz = np.where(rms_all >= edge_thr)[0]
    if len(nz) == 0:
        return wav.astype(np.float32)
    start_i = max(0, int(nz[0]) - 2) * hop
    end_i = min(len(wav), (int(nz[-1]) + 3) * hop)
    trimmed = wav[start_i:end_i].copy()

    n_frames = len(trimmed) // hop
    if n_frames < 10:
        return trimmed.astype(np.float32)
    rms = np.array([np.sqrt(np.mean(trimmed[i * hop : (i + 1) * hop] ** 2)) for i in range(n_frames)])
    thr = max(float(np.max(rms)) * 0.025, 1e-4)
    silent = rms < thr
    max_f = int(max_dead_ms / 10)
    keep_half = int(sr * (cap_ms / 2.0) / 1000.0)
    xf_s = int(sr * 0.012)

    cuts, i = [], 0
    while i < n_frames:
        if silent[i]:
            j = i
            while j < n_frames and silent[j]:
                j += 1
            if i > 0 and j < n_frames and (j - i) > max_f:
                cuts.append((i * hop, j * hop))
            i = j
        else:
            i += 1
    if not cuts:
        return trimmed.astype(np.float32)

    pieces, prev = [], 0
    for s_s, e_s in cuts:
        le = min(e_s, s_s + keep_half + xf_s)
        rs = max(s_s, e_s - keep_half - xf_s)
        if le <= prev or rs <= le:
            continue
        pieces.append(trimmed[prev:le].copy())
        prev = rs
    pieces.append(trimmed[prev:].copy())

    out = pieces[0]
    for nxt in pieces[1:]:
        n = min(xf_s, len(out), len(nxt))
        t = np.linspace(0.0, np.pi, n, dtype=np.float32)
        blend = out[-n:] * 0.5 * (1 + np.cos(t)) + nxt[:n] * 0.5 * (1 - np.cos(t))
        out = np.concatenate([out[:-n], blend, nxt[n:]])
    return out.astype(np.float32)


def apply_warm_eq(wav: np.ndarray, sr: int) -> np.ndarray:
    from scipy import signal

    sos_hp = signal.butter(2, 75.0, btype="highpass", fs=sr, output="sos")
    out = signal.sosfiltfilt(sos_hp, wav)
    A = 10.0 ** (0.9 / 40.0)
    w0 = 2.0 * np.pi * 3000.0 / sr
    alpha = np.sin(w0) / 2.0
    b0, b1, b2 = 1.0 + alpha * A, -2.0 * np.cos(w0), 1.0 - alpha * A
    a0, a1, a2 = 1.0 + alpha / A, -2.0 * np.cos(w0), 1.0 - alpha / A
    sos_pk = np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)
    return signal.sosfiltfilt(sos_pk, out).astype(np.float32)


def cmd_synth(args):
    from pathlib import Path
    import soundfile as sf

    tts_root = Path(os.environ.get("INDEXTTS_ROOT", os.path.join(BASE_DIR, "index-tts-2.5.0")))
    tts_cache = Path(os.environ.get("INDEXTTS_CACHE", os.path.join(TMP_DIR, "indextts_cache")))
    os.chdir(tts_root)
    for var, folder in {
        "TMP": "tmp", "TEMP": "tmp", "TMPDIR": "tmp", "HOME": "home", "USERPROFILE": "home",
        "APPDATA": "home/Roaming", "LOCALAPPDATA": "home/Local", "XDG_CACHE_HOME": "cache",
        "HF_HOME": "hf", "HF_HUB_CACHE": "hf/hub", "MODELSCOPE_CACHE": "modelscope",
        "TORCH_HOME": "torch", "TORCHINDUCTOR_CACHE_DIR": "inductor", "CUDA_CACHE_PATH": "cuda",
        "NUMBA_CACHE_DIR": "numba", "MPLCONFIGDIR": "mpl", "NLTK_DATA": "nltk",
        "PYTHONPYCACHEPREFIX": "pycache",
    }.items():
        dest = tts_cache / folder
        dest.mkdir(parents=True, exist_ok=True)
        os.environ[var] = str(dest)
    os.environ["PATH"] = str(tts_cache / "bin") + os.pathsep + os.environ.get("PATH", "")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["USE_MODELSCOPE"] = "true"
    if args.device == "cpu":
        os.environ["CUDA_VISIBLE_DEVICES"] = "-1"

    sys.path.insert(0, str(tts_root))
    import torch
    from indextts.infer_v2_5 import IndexTTS2

    with open(args.script, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    os.makedirs(args.out, exist_ok=True)
    seg_dir = os.path.join(args.out, "segments")
    os.makedirs(seg_dir, exist_ok=True)

    only_ids = set(x.strip() for x in args.only.split(",") if x.strip()) if args.only else None

    print(f"[synth] Loading IndexTTS 2.5.0 (device={args.device}, ref={os.path.basename(REF_WAV)})...", flush=True)
    model = IndexTTS2(
        cfg_path="checkpoints/config.yaml",
        model_dir="checkpoints",
        use_bf16=False,
        device=args.device,
        use_qwen_emo=False,
    )
    sr = 22050

    target_rms = 0.145
    merged = [np.zeros(int(sr * 0.04), dtype=np.float32)]
    manifest = []
    cursor_s = 0.04

    for idx, line in enumerate(cfg["lines"]):
        lid = line["id"]
        seg_path = os.path.join(seg_dir, f"{lid}.wav")
        raw_path = os.path.join(seg_dir, f"_{lid}_raw.wav")
        need_gen = (only_ids is None and not os.path.exists(seg_path)) or (only_ids is not None and lid in only_ids) or (not os.path.exists(seg_path))
        if args.force:
            need_gen = True

        if need_gen:
            seed = int(line.get("seed", 711 + idx))
            torch.manual_seed(seed)
            spoken_text = clean_for_indextts(line["spoken"])
            lang = line.get("lang", "zh")
            model.infer(
                spk_audio_prompt=REF_WAV,
                text=spoken_text,
                output_path=raw_path,
                lang=lang,
                interval_silence=100,
                verbose=False,
                duration_factor=float(line.get("duration_factor", 1.0)),
                text_normalization=True,
            )
            raw, sr = sf.read(raw_path, dtype="float32")
            if raw.ndim > 1:
                raw = raw.mean(axis=1)
            try:
                os.remove(raw_path)
            except OSError:
                pass
            clean = prosody_trim(raw, sr)
            active = clean[np.abs(clean) > 0.01]
            cur_rms = float(np.sqrt(np.mean(active ** 2))) + 1e-6 if len(active) else 0.05
            gain = float(line.get("gain", 1.0))
            clean = np.clip(clean * (target_rms / cur_rms) * gain, -0.95, 0.95).astype(np.float32)
            sf.write(seg_path, clean, sr, subtype="PCM_16")
        else:
            clean, sr = sf.read(seg_path, dtype="float32")
            if clean.ndim > 1:
                clean = clean.mean(axis=1)

        dur_s = len(clean) / float(sr)
        pause_ms = int(line.get("pause_after_ms", 120))
        manifest.append({
            "id": lid,
            "scene": line.get("scene", ""),
            "start_s": round(cursor_s, 3),
            "end_s": round(cursor_s + dur_s, 3),
            "dur_s": round(dur_s, 3),
            "pause_after_ms": pause_ms,
            "spoken_clean": strip_markup(line["spoken"]),
            "subtitle": line.get("subtitle", strip_markup(line["spoken"])),
            "english_terms": line.get("english_terms", []),
            "wav": seg_path,
        })
        merged.append(clean)
        merged.append(np.zeros(int(sr * pause_ms / 1000.0), dtype=np.float32))
        cursor_s += dur_s + pause_ms / 1000.0
        tag = "GEN" if need_gen else "REUSE"
        print(f"  [{tag}] {lid} dur={dur_s:.2f}s | {strip_markup(line['spoken'])[:38]}", flush=True)

    full = apply_warm_eq(np.concatenate(merged), sr)
    full = np.clip(full / (np.max(np.abs(full)) + 1e-6) * 0.90, -1.0, 1.0).astype(np.float32)
    full_path = os.path.join(args.out, "vocal_master.wav")
    sf.write(full_path, full, sr, subtype="PCM_16")

    man_path = os.path.join(args.out, "vocal_manifest.json")
    with open(man_path, "w", encoding="utf-8") as f:
        json.dump({"engine": "IndexTTS-2.5", "sr": sr, "fps": cfg.get("fps", 30), "total_s": round(len(full) / sr, 3), "master_wav": full_path, "lines": manifest}, f, ensure_ascii=False, indent=2)
    print(f"[SYNTH DONE] {full_path} ({len(full)/sr:.2f}s)", flush=True)


# 常用繁转简映射字典（避免 Whisper 输出繁体字掩盖真正的中文错音/吞字/读反）
T2S_DICT = {
    "後": "后", "裏": "里", "裡": "里", "麼": "么", "幹": "干", "複": "复", "發": "发", "為": "为",
    "還": "还", "這": "这", "個": "个", "進": "进", "對": "对", "話": "话", "說": "说", "開": "开",
    "關": "关", "時": "时", "間": "间", "點": "点", "記": "记", "錄": "录", "壓": "压", "縮": "缩",
    "檔": "档", "選": "选", "換": "换", "額": "额", "讀": "读", "錯": "错", "動": "动", "問": "问",
    "題": "题", "單": "单", "窗": "窗", "潔": "洁", "淨": "净", "絕": "绝", "邊": "边", "過": "过",
    "雜": "杂", "亂": "乱", "結": "结", "論": "论", "徑": "径", "硬": "硬", "盤": "盘", "槓": "杠",
    "車": "车", "頭": "头", "樣": "样", "費": "费", "實": "实", "萬": "万", "別": "别", "調": "调",
    "輕": "轻", "當": "当", "張": "张", "紙": "纸", "條": "条", "鍵": "键", "無": "无", "讓": "让",
    "會": "会", "來": "来", "從": "从", "處": "处", "區": "区", "準": "准", "覺": "觉", "慣": "惯",
    "習": "习", "慣": "惯", "順": "顺", "徹": "彻", "底": "底", "確": "确", "輸": "输", "框": "框",
    "刪": "删", "減": "减", "總": "总", "體": "体", "機": "机", "網": "网", "頁": "页", "顯": "显",
    "示": "示", "給": "给", "細": "细", "節": "节", "與": "与", "專": "专", "業": "业", "兩": "两",
    "嚴": "严", "豐": "丰", "臨": "临", "義": "义", "書": "书", "買": "买", "雲": "云", "產": "产",
    "僅": "仅", "們": "们", "價": "价", "優": "优", "傳": "传", "傷": "伤", "餘": "余", "偵": "侦",
    "側": "侧", "儲": "储", "兒": "儿", "黨": "党", "興": "兴", "內": "内", "寫": "写", "衝": "冲",
    "決": "决", "況": "况", "幾": "几", "擊": "击", "劃": "划", "劉": "刘", "則": "则", "剛": "刚",
    "創": "创", "劇": "剧", "勸": "劝", "辦": "办", "務": "务", "勵": "励", "勁": "劲", "勞": "劳",
    "勢": "势", "匯": "汇", "協": "协", "賣": "卖", "衛": "卫", "卻": "却", "參": "参", "雙": "双",
    "變": "变", "疊": "叠", "號": "号", "聽": "听", "啟": "启", "嗎": "吗", "員": "员", "響": "响",
    "國": "国", "圍": "围", "園": "园", "圓": "圆", "圖": "图", "團": "团", "場": "场", "壞": "坏",
    "塊": "块", "堅": "坚", "報": "报", "夠": "够", "夢": "梦", "夾": "夹", "奪": "夺", "學": "学",
    "寶": "宝", "審": "审", "憲": "宪", "寬": "宽", "尋": "寻", "導": "导", "將": "将", "爾": "尔",
    "盡": "尽", "層": "层", "屬": "属", "師": "师", "帳": "账", "帶": "带", "幀": "帧", "幫": "帮",
    "幣": "币", "並": "并", "廣": "广", "應": "应", "廢": "废", "異": "异", "棄": "弃", "強": "强",
    "歸": "归", "復": "复", "徵": "征", "憶": "忆", "態": "态", "懶": "懒", "懼": "惧", "戲": "戏",
    "捨": "舍", "據": "据", "捲": "卷", "掃": "扫", "掛": "挂", "採": "采", "揚": "扬", "揮": "挥",
    "損": "损", "搖": "摇", "搶": "抢", "擺": "摆", "攤": "摊", "攔": "拦", "敗": "败", "敵": "敌",
    "數": "数", "斷": "断", "晉": "晋", "暫": "暂", "曆": "历", "曉": "晓", "術": "术", "殺": "杀",
    "權": "权", "極": "极", "構": "构", "標": "标", "欄": "栏", "樹": "树", "檢": "检", "歡": "欢",
    "毀": "毁", "畢": "毕", "氣": "气", "沒": "没", "滅": "灭", "滿": "满", "濾": "滤", "灣": "湾",
    "煉": "炼", "煩": "烦", "燒": "烧", "營": "营", "爛": "烂", "牆": "墙", "狀": "状", "獨": "独",
    "獲": "获", "環": "环", "現": "现", "電": "电", "畫": "画", "暢": "畅", "瘋": "疯", "發": "发",
    "監": "监", "眾": "众", "礦": "矿", "碼": "码", "礙": "碍", "禮": "礼", "離": "离", "種": "种",
    "稱": "称", "積": "积", "穩": "稳", "窮": "穷", "競": "竞", "筆": "笔", "篩": "筛", "籌": "筹",
    "簽": "签", "簡": "简", "範": "范", "築": "筑", "類": "类", "紅": "红", "約": "约", "級": "级",
    "紀": "纪", "純": "纯", "綱": "纲", "納": "纳", "縱": "纵", "紛": "纷", "紋": "纹", "線": "线",
    "練": "练", "組": "组", "織": "织", "終": "终", "經": "经", "綁": "绑", "繞": "绕", "繪": "绘",
    "絡": "络", "統": "统", "繼": "继", "績": "绩", "緒": "绪", "續": "续", "維": "维", "綿": "绵",
    "綜": "综", "綠": "绿", "緩": "缓", "編": "编", "緣": "缘", "縮": "缩", "罰": "罚", "罷": "罢",
    "羅": "罗", "翻": "翻", "聯": "联", "聰": "聪", "聲": "声", "職": "职", "肅": "肃", "脫": "脱",
    "腦": "脑", "腳": "脚", "騰": "腾", "臉": "脸", "舉": "举", "舊": "旧", "艱": "艰", "藝": "艺",
    "蘇": "苏", "萬": "万", "葉": "叶", "著": "著", "蓋": "盖", "藍": "蓝", "藏": "藏", "藥": "药",
    "虛": "虚", "補": "补", "裝": "装", "製": "制", "襯": "衬", "見": "见", "觀": "观", "規": "规",
    "視": "视", "覽": "览", "觸": "触", "計": "计", "訂": "订", "訊": "讯", "討": "讨", "訓": "训",
    "託": "托", "訪": "访", "設": "设", "許": "许", "訴": "诉", "診": "诊", "註": "注", "証": "证",
    "評": "评", "詞": "词", "詢": "询", "試": "试", "詩": "诗", "話": "话", "該": "该", "詳": "详",
    "誇": "夸", "認": "认", "誘": "诱", "語": "语", "誠": "诚", "誤": "误", "說": "说", "誰": "谁",
    "課": "课", "誼": "谊", "談": "谈", "請": "请", "諒": "谅", "諸": "诸", "諾": "诺", "謀": "谋",
    "謂": "谓", "謎": "谜", "謙": "谦", "講": "讲", "謝": "谢", "證": "证", "識": "识", "譜": "谱",
    "譯": "译", "議": "议", "護": "护", "譽": "誉", "讓": "让", "讚": "赞", "負": "负", "財": "财",
    "貢": "贡", "貧": "贫", "貨": "货", "販": "贩", "貪": "贪", "貫": "贯", "責": "责", "貴": "贵",
    "買": "买", "貸": "贷", "貼": "贴", "貿": "贸", "賀": "贺", "資": "资", "賓": "宾", "賜": "赐",
    "賞": "赏", "賠": "赔", "賢": "贤", "質": "质", "賴": "赖", "賺": "赚", "購": "购", "賽": "赛",
    "贈": "赠", "贏": "赢", "趕": "赶", "趨": "趋", "跡": "迹", "躍": "跃", "軌": "轨", "軍": "军",
    "軟": "软", "軸": "轴", "較": "较", "載": "载", "輔": "辅", "輛": "辆", "輝": "辉", "輩": "辈",
    "輪": "轮", "輯": "辑", "轉": "转", "辦": "办", "辭": "辞", "辯": "辩", "農": "农", "這": "这",
    "通": "通", "連": "连", "週": "周", "違": "违", "遠": "远", "適": "适", "遭": "遭", "遲": "迟",
    "遷": "迁", "遺": "遗", "邁": "迈", "鄰": "邻", "釋": "释", "針": "针", "釣": "钓", "鐘": "钟",
    "鋼": "钢", "鑰": "钥", "錄": "录", "錢": "钱", "錦": "锦", "錫": "锡", "錯": "错", "錶": "表",
    "鍋": "锅", "鍛": "锻", "鎖": "锁", "鎮": "镇", "鏈": "链", "鏡": "镜", "鐵": "铁", "鑑": "鉴",
    "長": "长", "門": "门", "閃": "闪", "閉": "闭", "閒": "闲", "閣": "阁", "閱": "阅", "闊": "阔",
    "闖": "闯", "闡": "阐", "陽": "阳", "陰": "阴", "陣": "阵", "階": "阶", "際": "际", "陸": "陆",
    "陳": "陈", "險": "险", "隨": "随", "隱": "隐", "隻": "只", "難": "难", "雖": "虽", "雙": "双",
    "雜": "杂", "雞": "鸡", "離": "离", "電": "电", "霧": "雾", "靈": "灵", "靜": "静", "響": "响",
    "頁": "页", "頂": "顶", "項": "项", "須": "须", "預": "预", "頑": "顽", "頒": "颁", "頓": "顿",
    "領": "领", "頭": "头", "頻": "频", "顆": "颗", "題": "题", "額": "额", "顏": "颜", "願": "愿",
    "顛": "颠", "顧": "顾", "顯": "显", "風": "风", "飄": "飘", "飛": "飞", "飯": "饭", "飲": "饮",
    "飾": "饰", "飽": "饱", "餓": "饿", "館": "馆", "馬": "马", "駐": "驻", "駕": "驾", "驗": "验",
    "騎": "骑", "騙": "骗", "騰": "腾", "騷": "骚", "驅": "驱", "驚": "惊", "驟": "骤", "體": "体",
    "髮": "发", "鬆": "松", "鬥": "斗", "鬧": "闹", "魚": "鱼", "魯": "鲁", "鮮": "鲜", "鳥": "鸟",
    "鳴": "鸣", "鳳": "凤", "鶴": "鹤", "鷹": "鹰", "鹽": "盐", "麗": "丽", "麥": "麦", "麵": "面",
    "黃": "黄", "點": "点", "默": "默", "齊": "齐", "齒": "齿", "齡": "龄", "龍": "龙", "龜": "龟",
}


def to_simplified(s: str) -> str:
    return "".join(T2S_DICT.get(ch, ch) for ch in s)


def norm_zh_en(s: str) -> str:
    s = to_simplified(s)
    return "".join(c for c in s if "\u4e00" <= c <= "\u9fff" or (c.isascii() and c.isalnum())).upper()


def diff_zh_chars(expected: str, heard: str) -> List[str]:
    """逐字比对简体中文原稿与 Whisper 听写结果，精确揪出错字、漏字与读反。"""
    e = "".join(c for c in to_simplified(expected) if "\u4e00" <= c <= "\u9fff")
    h = "".join(c for c in to_simplified(heard) if "\u4e00" <= c <= "\u9fff")
    sm = SequenceMatcher(None, e, h)
    diffs = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace":
            diffs.append(f"错读:{e[i1:i2]}→{h[j1:j2]}")
        elif tag == "delete":
            diffs.append(f"漏字:{e[i1:i2]}")
        elif tag == "insert":
            diffs.append(f"多字:+{h[j1:j2]}")
    return diffs


def cmd_check(args):
    from faster_whisper import WhisperModel

    with open(args.manifest, "r", encoding="utf-8") as f:
        man = json.load(f)

    master_wav = man["master_wav"]
    fps = int(man.get("fps", 30))

    # 1. 读取主 WAV 并导出每帧 RMS 声浪包络（仅用 stdlib wave + numpy）
    with wave.open(master_wav, "rb") as wf:
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    vocal = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    total_frames = int(round(len(vocal) / sr * fps))
    frame_samp = sr / fps
    rms_list = []
    for fi in range(total_frames):
        ch = vocal[int(fi * frame_samp) : min(len(vocal), int((fi + 1) * frame_samp))]
        rms_list.append(float(np.sqrt(np.mean(ch ** 2))) if len(ch) else 0.0)
    rms_arr = np.array(rms_list, dtype=np.float32)
    nz = rms_arr[rms_arr > 0.005]
    p95 = float(np.percentile(nz, 95)) if len(nz) else 0.1
    rms_norm = np.convolve(np.clip(rms_arr / (p95 + 1e-6), 0, 1), [0.25, 0.5, 0.25], mode="same")

    # 2. Whisper 逐句听写 + 英文/专有名词专项读音告警
    print("[check] Loading faster-whisper-base...", flush=True)
    model = WhisperModel("base", device="cpu", compute_type="int8", download_root=os.path.join(TMP_DIR, "whisper_models"), local_files_only=False)

    qa_lines = []
    alerts = []
    for item in man["lines"]:
        segs, _ = model.transcribe(
            item["wav"],
            language="zh",
            vad_filter=True,
            condition_on_previous_text=False,
            beam_size=5,
            word_timestamps=True,
        )
        words = []
        heard_parts = []
        for s in segs:
            heard_parts.append(s.text.strip())
            if s.words:
                for w in s.words:
                    words.append({"w": w.word.strip(), "s": round(item["start_s"] + w.start, 3), "e": round(item["start_s"] + w.end, 3)})
        heard = to_simplified("".join(heard_parts))
        ratio = SequenceMatcher(None, norm_zh_en(item["spoken_clean"]), norm_zh_en(heard)).ratio()
        zh_diffs = diff_zh_chars(item["spoken_clean"], heard)

        # 专项核查该句是否含英文词（自动从 subtitle/english_terms 提取），提示人工重点复听
        en_terms = list(item.get("english_terms") or [])
        en_terms += re.findall(r"[A-Za-z][A-Za-z0-9._-]{1,}", item.get("subtitle", ""))
        en_terms = sorted(set(en_terms))

        flags = []
        if ratio < 0.88 or len(zh_diffs) >= 2:
            flags.append(f"BLOCK_ZH_ERR(sim={ratio:.2f}, diffs={len(zh_diffs)})")
        if en_terms:
            flags.append(f"VERIFY_EN({','.join(en_terms)})")

        status = "BLOCK_ZH" if (ratio < 0.88 or len(zh_diffs) >= 2) else ("CHECK_EN" if en_terms else "OK")
        if status != "OK":
            alerts.append({
                "id": item["id"],
                "status": status,
                "flags": flags,
                "zh_diffs": zh_diffs,
                "expected": item["spoken_clean"],
                "heard": heard,
            })
        diff_preview = " | ".join(zh_diffs[:6]) if zh_diffs else "零差异"
        print(f"  {item['id']} [{status:8s} {ratio:.2f}] diffs=[{diff_preview}] | {flags}", flush=True)
        qa_lines.append({
            "id": item["id"],
            "status": status,
            "similarity": round(ratio, 3),
            "flags": flags,
            "zh_diffs": zh_diffs,
            "expected": item["spoken_clean"],
            "heard": heard,
            "start_s": item["start_s"],
            "end_s": item["end_s"],
            "words": words,
        })

    out_dir = os.path.dirname(os.path.abspath(args.manifest))
    out_json = os.path.join(out_dir, "audio_qa_report.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(
            {
                "fps": fps,
                "total_frames": total_frames,
                "alerts_count": len(alerts),
                "alerts": alerts,
                "lines": qa_lines,
                "rms_per_frame": [round(float(x), 3) for x in rms_norm],
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"[CHECK DONE] {out_json} | total_frames={total_frames} | alerts={len(alerts)}", flush=True)


def main():
    ap = argparse.ArgumentParser(description="IndexTTS 2.5.0 Voice Synthesis & Whisper QA Tool")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("synth", help="用 IndexTTS 2.5.0 (.venv) 合成活人顿挫配音")
    p1.add_argument("--script", required=True, help="台词 JSON 路径")
    p1.add_argument("--out", required=True, help="Output directory path")
    p1.add_argument("--only", default=None, help="仅重生成指定 ID（逗号分隔，如 L02,L05）")
    p1.add_argument("--force", action="store_true", help="强制全部重新生成")
    p1.add_argument("--device", default="cpu", choices=["cpu", "cuda:0"], help="推理设备（默认 cpu，避免 GTX 1650 4GB 显存换页变慢）")

    p2 = sub.add_parser("check", help="用系统 python + .pylibs 听写核验与导出声浪")
    p2.add_argument("--manifest", required=True, help="synth 生成的 vocal_manifest.json 路径")

    args = ap.parse_args()
    if args.cmd == "synth":
        cmd_synth(args)
    else:
        cmd_check(args)


if __name__ == "__main__":
    main()
