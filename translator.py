import re
import os
import time

# CK3 markup patterns that must survive translation unchanged
_PRESERVE_PATTERNS = [
    r'\[[^\]]+\]',         # [Scope.GetName] etc.
    r'\$[A-Za-z0-9_]+\$',  # $VARIABLE$
    r'#[a-zA-Z_!]+',       # #bold  #color  #!
    r'\\n',                # newline escape
    r'@[A-Za-z0-9_]+!',    # @icon!
]
_PRESERVE_RE = re.compile('|'.join(f'({p})' for p in _PRESERVE_PATTERNS))

_YML_LINE_RE = re.compile(r'^( +)([A-Za-z0-9_.\-]+):(\d+) "(.*)"(.*)$')

PROVIDERS = {
    "Google Çeviri (Ücretsiz)": {
        "models": [],
        "key_label": "API anahtarı gerekmez",
        "has_model": False,
        "has_key": False,
    },
    "Anthropic (Claude)": {
        "models": ["claude-sonnet-4-6", "claude-haiku-4-5-20251001", "claude-opus-4-8"],
        "key_label": "Anthropic API Anahtarı",
        "has_model": True,
        "has_key": True,
    },
    "OpenAI (GPT)": {
        "models": ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"],
        "key_label": "OpenAI API Anahtarı",
        "has_model": True,
        "has_key": True,
    },
    "Google Gemini": {
        "models": ["gemini-2.0-flash", "gemini-1.5-flash", "gemini-1.5-pro"],
        "key_label": "Google AI API Anahtarı",
        "has_model": True,
        "has_key": True,
    },
    "DeepL": {
        "models": [],
        "key_label": "DeepL API Anahtarı",
        "has_model": False,
        "has_key": True,
    },
}


# ─── Markup protection ────────────────────────────────────────────────────────

def _protect(text: str) -> tuple[str, dict]:
    phs: dict[str, str] = {}
    counter = [0]

    def replace(m):
        ph = f'§{counter[0]}§'
        phs[ph] = m.group(0)
        counter[0] += 1
        return ph

    return _PRESERVE_RE.sub(replace, text), phs


def _restore(text: str, phs: dict) -> str:
    for ph, token in phs.items():
        text = text.replace(ph, token)
    return text


# ─── CK3 .yml parsing ─────────────────────────────────────────────────────────

def _parse_yml(filepath: str) -> tuple[str, list[dict]]:
    with open(filepath, encoding='utf-8-sig') as f:
        raw_lines = f.readlines()

    lang_tag = 'l_english'
    lines = []
    for raw in raw_lines:
        stripped = raw.rstrip('\n')
        if stripped.startswith('l_') and stripped.rstrip().endswith(':'):
            lang_tag = stripped.strip().rstrip(':')
            lines.append({'type': 'header', 'raw': raw})
            continue
        m = _YML_LINE_RE.match(stripped)
        if m:
            indent, key, number, value, suffix = m.groups()
            lines.append({
                'type': 'entry', 'raw': raw,
                'indent': indent, 'key': key,
                'number': number, 'value': value, 'suffix': suffix,
            })
        else:
            lines.append({'type': 'other', 'raw': raw})
    return lang_tag, lines


def _build_line(entry: dict, translated: str) -> str:
    return f'{entry["indent"]}{entry["key"]}:{entry["number"]} "{translated}"{entry["suffix"]}\n'


# ─── Translation prompt (shared) ─────────────────────────────────────────────

_SYSTEM = (
    "You are a professional translator for the video game Crusader Kings III (CK3). "
    "Translate English strings to Turkish.\n"
    "Rules:\n"
    "- Preserve placeholders like §0§, §1§, §2§ etc. exactly as-is.\n"
    "- Keep CK3 game terms (feudal ranks, council titles, culture names) appropriate.\n"
    "- Use formal medieval Turkish tone.\n"
    "- Output ONLY the numbered translations, one per line (1. ... 2. ...).\n"
    "- No explanations, no extra text."
)

def _make_prompt(texts: list[str]) -> str:
    numbered = '\n'.join(f'{i+1}. {t}' for i, t in enumerate(texts))
    return f"{_SYSTEM}\n\n{numbered}"


def _parse_numbered_response(text: str, expected: int) -> list[str]:
    results = []
    for line in text.strip().split('\n'):
        m = re.match(r'^\d+\.\s*(.*)', line.strip())
        if m:
            results.append(m.group(1).strip())
    return results if len(results) == expected else None


def _with_retry(fn, *args, retries=4, **kwargs):
    """Call fn with exponential backoff on rate-limit / server errors."""
    delay = 5
    for attempt in range(retries):
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            msg = str(e).lower()
            is_rate = any(k in msg for k in ('429', 'quota', 'rate', 'resource exhausted',
                                              'too many requests', '503', '500', 'overloaded'))
            if is_rate and attempt < retries - 1:
                time.sleep(delay)
                delay *= 2
            else:
                raise


# ─── Provider-specific batch translators ─────────────────────────────────────

def _translate_anthropic(texts: list[str], api_key: str, model: str) -> list[str]:
    import anthropic
    client = anthropic.Anthropic(api_key=api_key)
    def call():
        resp = client.messages.create(
            model=model, max_tokens=4096,
            messages=[{'role': 'user', 'content': _make_prompt(texts)}],
        )
        return _parse_numbered_response(resp.content[0].text, len(texts))
    result = _with_retry(call)
    return result or texts


def _translate_openai(texts: list[str], api_key: str, model: str) -> list[str]:
    from openai import OpenAI
    client = OpenAI(api_key=api_key)
    def call():
        resp = client.chat.completions.create(
            model=model, max_tokens=4096,
            messages=[{'role': 'user', 'content': _make_prompt(texts)}],
        )
        return _parse_numbered_response(resp.choices[0].message.content, len(texts))
    result = _with_retry(call)
    return result or texts


def _translate_gemini(texts: list[str], api_key: str, model: str) -> list[str]:
    import google.generativeai as genai
    genai.configure(api_key=api_key)
    m = genai.GenerativeModel(model)
    def call():
        resp = m.generate_content(_make_prompt(texts))
        return _parse_numbered_response(resp.text, len(texts))
    result = _with_retry(call)
    return result or texts


def _translate_deepl(texts: list[str], api_key: str, **_) -> list[str]:
    import deepl
    translator = deepl.Translator(api_key)
    results = _with_retry(translator.translate_text, texts, target_lang='TR')
    return [r.text for r in results]


def _translate_google_free(texts: list[str], **_) -> list[str]:
    import requests
    def call():
        resp = requests.post(
            'https://translate.googleapis.com/translate_a/t',
            params={'client': 'gtx', 'sl': 'en', 'tl': 'tr'},
            data=[('q', t) for t in texts],
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, list) and len(data) == len(texts):
            return [item if isinstance(item, str) else item[0] for item in data]
        return None
    result = _with_retry(call)
    return result if result else texts


_TRANSLATE_FN = {
    "Google Çeviri (Ücretsiz)": _translate_google_free,
    "Anthropic (Claude)":       _translate_anthropic,
    "OpenAI (GPT)":             _translate_openai,
    "Google Gemini":            _translate_gemini,
    "DeepL":                    _translate_deepl,
}


# ─── Public API ──────────────────────────────────────────────────────────────

# Gemini free tier: 15 RPM → be conservative
_BATCH_DELAY = {
    "Google Çeviri (Ücretsiz)": 0,   # delay is per-item inside the function
    "Google Gemini":            4.5,
    "Anthropic (Claude)":       0.5,
    "OpenAI (GPT)":             0.5,
    "DeepL":                    0.2,
}
_BATCH_SIZE = {
    "Google Çeviri (Ücretsiz)": 30,
    "Google Gemini":            20,
    "Anthropic (Claude)":       40,
    "OpenAI (GPT)":             40,
    "DeepL":                    50,
}


def translate_file(
    filepath: str,
    output_dir: str,
    api_key: str,
    provider: str = "Anthropic (Claude)",
    model: str = "claude-sonnet-4-6",
    batch_size: int = None,
    progress_callback=None,
) -> str:
    if batch_size is None:
        batch_size = _BATCH_SIZE.get(provider, 40)
    delay = _BATCH_DELAY.get(provider, 0.5)

    _, lines = _parse_yml(filepath)
    entries = [l for l in lines if l['type'] == 'entry']
    total = len(entries)

    if total == 0:
        return _write_empty(filepath, output_dir, lines)

    for entry in entries:
        protected, phs = _protect(entry['value'])
        entry['_protected'] = protected
        entry['_phs'] = phs

    fn = _TRANSLATE_FN[provider]
    translated_values: list[str] = [''] * total

    for start in range(0, total, batch_size):
        batch = entries[start:start + batch_size]
        texts = [e['_protected'] for e in batch]
        translations = fn(texts, api_key=api_key, model=model)
        for i, (entry, tr) in enumerate(zip(batch, translations)):
            translated_values[start + i] = _restore(tr, entry['_phs'])
        if progress_callback:
            progress_callback(min(start + batch_size, total), total)
        if start + batch_size < total:
            time.sleep(delay)

    return _write_output(filepath, output_dir, lines, translated_values)


def _write_empty(filepath, output_dir, lines):
    return _write_output(filepath, output_dir, lines, [])


def _write_output(filepath, output_dir, lines, translated_values):
    entry_idx = 0
    out_lines = []
    for line in lines:
        if line['type'] == 'header':
            out_lines.append('l_turkish:\n')
        elif line['type'] == 'entry':
            val = translated_values[entry_idx] if entry_idx < len(translated_values) else line['value']
            out_lines.append(_build_line(line, val))
            entry_idx += 1
        else:
            out_lines.append(line['raw'])

    basename = os.path.basename(filepath)
    new_name = re.sub(r'l_\w+', 'l_turkish', basename)
    if new_name == basename:
        new_name = os.path.splitext(basename)[0] + '_l_turkish.yml'

    out_path = os.path.join(output_dir, new_name)
    os.makedirs(output_dir, exist_ok=True)
    with open(out_path, 'w', encoding='utf-8-sig') as f:
        f.writelines(out_lines)
    return out_path
