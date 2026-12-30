#!/usr/bin/env python3
"""Operation Sanctuary postprocess for system-area Japanese literals.

The portable extraction starts at line 7255, so caption/menu/save-date strings
in the system area are deliberately patched here after build_patches. The
substitutions are line-scoped because small units such as 月/日/時/分 have
different rendering needs in the quicksave and normal-save composers.
"""
import json
import re
import sys
from pathlib import Path


from injectlib import load_script, encode_text

NAME_ASSIGNMENT_RE = re.compile(r'(\bmov\s+\$name\s*,\s*")([^"]*)(")')

# ONScripter sprite text (":s/...;#rrggbb" string sprites) skips ASCII spaces
# by default, which silently concatenates every word of English text rendered
# through lsp sprites — choices, nameplates, save-screen comments. A backtick
# as the first text byte disables whitespace skipping for the rest of the
# string. The sprite tag parser consumes the directive and every leading
# #rrggbb block, so the backtick must sit immediately after the final color
# code (verified against ONScripter-EN parseTaggedString/drawString 2026-12-15).
# 59 directive literals exist in the original script.
SPRITE_WHITESPACE_RE = re.compile(r'(":s/[^";]*?;(?:#[0-9a-fA-F]{6})+)')
EXPECTED_SPRITE_WHITESPACE_FIXES = 59

# line -> list of (old, new, required_count)
SUBSTITUTIONS = {
    15: [("月は東に日は西に ～Operation Sanctuary～", "Tsuki wa Higashi ni Hi wa Nishi ni ~Operation Sanctuary~", 1)],
    48: [("終了", "Quit", 1)],
    # Quicksave date composer: in-game MM/DD, real MM/DD, HH:MM:SS.
    926: [('add $10,"月"', 'add $10,"/"', 1)],
    930: [('add $10,"日／"', 'add $10," / "', 1)],
    942: [('add $10,"月0"', 'add $10,"/0"', 1)],
    943: [('add $10,"月"', 'add $10,"/"', 1)],
    945: [('add $10,"日"', 'add $10," "', 1)],
    955: [('add $10,"時"', 'add $10,":"', 1)],
    960: [('add $10,"分"', 'add $10,":"', 1)],
    965: [('add $10,"秒"', 'add $10,""', 1)],
    # Nameplate brackets. ONScripter-Yuri renders string sprites proportionally
    # only in english mode AND only when the string is pure ASCII
    # (isProportionalStringSpriteText rejects any byte >= 0x80). The fullwidth
    # corner brackets in the nameplate construction force fixed-cell rendering,
    # which mangles Latin names — wide glyphs overlap into illegibility and the
    # closing bracket misrenders (verified on VM0 2026-12-15: "【Naoki】" drew as
    # uneven cells with a z-like final glyph). ASCII brackets keep the sprite
    # pure-ASCII so proportional advances apply.
    877: [("【", "[", 1), ("】", "]", 1)],
    880: [("【", "[", 1), ("】", "]", 1)],
    # Choice-string centering padding. The original pads sel_text to 52 bytes
    # with fullwidth spaces for Japanese fixed-width layout. The padding bytes
    # are >= 0x80, which forces fixed-cell sprite rendering and mangles the
    # English choice text on-device; padding by byte count is meaningless for
    # proportional Latin text anyway. The len query stays because later system
    # code inherits %0 conventions, but the conditional append is removed.
    1014: [(':if %0<52 mov %1,52:sub %1,%0:div %1,2:for %2=1 to %1:add $sel_text1,"　":next', '', 1)],
    1015: [(':if %0<52 mov %1,52:sub %1,%0:div %1,2:for %2=1 to %1:add $sel_text2,"　":next', '', 1)],
    1016: [(':if %0<52 mov %1,52:sub %1,%0:div %1,2:for %2=1 to %1:add $sel_text3,"　":next', '', 1)],
    # Backlog label for choice rows.
    1126: [("（選択肢）", "(Choice)", 1)],
    # Backlog speaker-field padding. ONScripter len/mid are byte-based; English
    # labels can have odd byte lengths, so pad one byte at a time rather than
    # relying on fullwidth-space pairs that only pad evenly.
    1527: [('if %0<14 mov %1,14:sub %1,%0:div %1,2:for %2=1 to %1:add $text_log,"　":next', 'if %0<14 mov %1,14:sub %1,%0:for %2=1 to %1:add $text_log," ":next', 1)],
    # Normal save-date composer: in-game MM/DD, real MM/DD, HH:MM.
    2256: [('add $10,"月"', 'add $10,"/"', 1)],
    2260: [('add $10,"日　"', 'add $10,"  "', 1)],
    2270: [('add $10,"月"', 'add $10,"/"', 1)],
    2275: [('add $10,"日"', 'add $10," "', 1)],
    2285: [('add $10,"時"', 'add $10,":"', 1)],
    2290: [('add $10,"分"', 'add $10,""', 1)],
    # Empty/initial save-slot labels.
    3646: [(" ※未登録　--月--日--時--分", "  *Empty --/-- --:--", 1)],
    3647: [(" ※未登録　--月--日--時--分", "  *Empty --/-- --:--", 1)],
    3653: [("--月--日／--月--日--時--分--秒", "--/-- / --/-- --:--:--", 1)],
    3654: [("--月--日／--月--日--時--分--秒", "--/-- / --/-- --:--:--", 1)],
    3655: [("--月--日／--月--日--時--分--秒", "--/-- / --/-- --:--:--", 1)],
}

# Content-scoped literals whose original line numbers move as story rows are
# paginated. These manual backlog nameplates duplicate speaker labels rather
# than deriving them from the already-translated mov $name assignments.
CONTENT_SUBSTITUTIONS = {
    'mov $name2,"【祐介】"': ('mov $name2,"[Yuusuke]"', 1),
    'mov $name2,"【直樹】"': ('mov $name2,"[Naoki]"', 1),
    'mov $name2,"【美琴】"': ('mov $name2,"[Mikoto]"', 1),
}

# These ending-scene lines are manually copied into the custom backlog. Their
# visible text rows are normal portable rows, so derive the backlog text from
# merged-en.jsonl once those rows are translated. Straight double quotes cannot
# be embedded in mov string literals, so outer dialogue quotes become apostrophes.
MANUAL_BACKLOG_ROWS = {
    '「……それじゃあな」': 118520,
    '「おう」': 118537,
    '「……いってらっしゃい」': 118553,
}
MANUAL_BACKLOG_RE = re.compile(r'(mov\s+\$log\s*,\s*")([^"]*)(")')


def postprocess(input_path: Path, output_path: Path) -> None:
    lines = load_script(input_path).split('\n')
    failures = []
    applied = 0
    for line_no, substitutions in SUBSTITUTIONS.items():
        if line_no < 1 or line_no > len(lines):
            failures.append(f'line {line_no}: outside script')
            continue
        index = line_no - 1
        for old, new, count in substitutions:
            actual = lines[index].count(old)
            if actual != count:
                failures.append(f'line {line_no}: expected {count}x {old!r}, found {actual}x')
                continue
            lines[index] = lines[index].replace(old, new)
            applied += 1

    content_applied = 0
    for old, (new, count) in CONTENT_SUBSTITUTIONS.items():
        actual = sum(line.count(old) for line in lines)
        if actual != count:
            failures.append(f'content substitution: expected {count}x {old!r}, found {actual}x')
            continue
        lines = [line.replace(old, new) for line in lines]
        content_applied += actual

    manual_backlog_applied = 0
    draft_path = Path(__file__).parent / 'draft-en.jsonl'
    translated_rows = {}
    if draft_path.exists():
        for raw in draft_path.read_text(encoding='utf-8').splitlines():
            if raw.strip():
                row = json.loads(raw)
                if row.get('target') and row.get('line_start') and not row.get('autofilled'):
                    translated_rows[int(row['line_start'])] = row['target']

    def replace_manual_backlog(match):
        nonlocal manual_backlog_applied
        source_literal = match.group(2)
        row_line = MANUAL_BACKLOG_ROWS.get(source_literal)
        target = translated_rows.get(row_line, '') if row_line else ''
        if not target:
            return match.group(0)
        backlog_text = target.strip().replace('"', "'")
        manual_backlog_applied += 1
        return match.group(1) + backlog_text + match.group(3)

    lines = [MANUAL_BACKLOG_RE.sub(replace_manual_backlog, line) if 'mov $log' in line else line for line in lines]

    if failures:
        for failure in failures:
            print('ERROR:', failure)
        raise SystemExit(f'{len(failures)} system substitutions failed; no output written')

    inventory_path = Path(__file__).parent / 'speaker-name-inventory.json'
    inventory = json.loads(inventory_path.read_text(encoding='utf-8'))
    speaker_map = inventory['mapping']
    unmapped = set()
    speaker_replacements = 0

    def replace_speaker(match):
        nonlocal speaker_replacements
        speaker = match.group(2)
        if speaker in speaker_map:
            speaker_replacements += 1
            return match.group(1) + speaker_map[speaker] + match.group(3)
        if speaker not in ('', '000'):
            unmapped.add(speaker)
        return match.group(0)

    lines = [NAME_ASSIGNMENT_RE.sub(replace_speaker, line) for line in lines]
    if unmapped:
        raise SystemExit('unmapped speaker labels: ' + ', '.join(sorted(unmapped)))
    expected_speakers = int(inventory['non_special_assignments'])
    if speaker_replacements != expected_speakers:
        raise SystemExit(f'expected {expected_speakers} speaker substitutions, applied {speaker_replacements}')

    whitespace_fixes = 0
    def insert_sprite_backtick(match):
        nonlocal whitespace_fixes
        whitespace_fixes += 1
        return match.group(1) + '`'
    lines = [SPRITE_WHITESPACE_RE.sub(insert_sprite_backtick, line) for line in lines]
    if whitespace_fixes != EXPECTED_SPRITE_WHITESPACE_FIXES:
        raise SystemExit(f'expected {EXPECTED_SPRITE_WHITESPACE_FIXES} sprite whitespace fixes, applied {whitespace_fixes}')

    # Enable ONScripter-EN english mode. Without it, English text lines are
    # parsed in the Japanese 2-byte-aware mode where %/?/$/" act as live
    # variable/array interpolation syntax: any translated line containing a
    # halfwidth question mark or starting with a quotation mark fatals the
    # engine with "Undeclared array number 0" (verified in-game 2026-12-15).
    # The command must go in the define section so it is active before any
    # text executes, and it must be inserted only after every line-scoped
    # substitution above has been verified against original line numbers.
    define_indexes = [i for i, line in enumerate(lines) if line.strip() == '*define']
    if len(define_indexes) != 1:
        raise SystemExit(f'expected exactly one *define line, found {len(define_indexes)}')
    lines.insert(define_indexes[0] + 1, 'english')

    output_path.write_bytes(encode_text('\n'.join(lines)))

    # UTF-8 plaintext sibling. ONScripter-EN detects 0.utf before nscript.dat
    # and enters UTF-8 mode: english mode activates implicitly, spaces render
    # proportional-width, and glyph advances are correct (cp932 mode renders
    # Latin with fixed hankaku metrics, mangling sprite text and degrading
    # dialogue). The strict cp932 round-trip of the XOR form proves every
    # character survives the transcode.
    utf_text = '\n'.join(lines)
    utf_path = output_path.parent / '0.utf'
    utf_path.write_text(utf_text, encoding='utf-8', newline='\n')

    print(f'postprocess: applied {applied}/{sum(len(v) for v in SUBSTITUTIONS.values())} system substitutions, {content_applied}/{sum(x[1] for x in CONTENT_SUBSTITUTIONS.values())} content substitutions, {manual_backlog_applied}/{len(MANUAL_BACKLOG_ROWS)} manual backlog substitutions, {whitespace_fixes} sprite whitespace fixes, and {speaker_replacements} speaker-name substitutions -> {output_path} (+ 0.utf)')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('usage: postprocess_script.py input.dat output.dat')
    postprocess(Path(sys.argv[1]), Path(sys.argv[2]))
