"""Build public reading pages from the existing public Markdown only.

Requires the existing markdown-it-py installation; never installs dependencies.
Run with --check to detect stale output without writing any files.
"""
import argparse
import hashlib
from html import escape
from importlib.metadata import version
from pathlib import Path
import re
from string import Template
import sys

try:
    from markdown_it import MarkdownIt
except ImportError:
    MarkdownIt = None

ROOT = Path(__file__).resolve().parents[1]
SITE_LAST_UPDATED = '2027-01-02'
SYNCED_INNER_PAGES = ('how-i-lead-qa.html', 'dlp-case.html')
SOURCE_BASE = 'https://github.com/sanyoii/sanyoii.github.io/blob/main/'
PAGES = (
    ('BTSE_CEX_PRODUCT_QUALITY_CASE_STUDY.md', 'btse-case.html', '交易、佣金與兌換測試'),
    ('TREND_MICRO_INCIDENT_BETA_SUPPORT_CASE_STUDY.md', 'trend-support-case.html', '客戶問題排查與產品改善'),
    ('ASML_AUTOMATION_LEADERSHIP_CASE_STUDY.md', 'asml-case.html', '自動化測試規劃與團隊帶領'),
    ('PUBLIC_QA_PRODUCT_QUALITY_RESUME.md', 'resume.html', None),
    ('PUBLIC_QA_LEAD_RESUME.md', 'resume-qa-lead.html', None),
)
LINKS = {SOURCE_BASE + source: output for source, output, _ in PAGES}
LINKS['https://sanyoii.github.io/'] = 'index.html'
LINKS['https://sanyoii.github.io/dlp-case.html'] = 'dlp-case.html'
LINKS['https://sanyoii.github.io/assets/William-Lu-Public-QA-Resume.pdf'] = 'assets/William-Lu-Public-QA-Resume.pdf'

EXPLORER_GROUPS = (
    ('Work cases (4)', '工作案例（4）', True, (
        ('asml-case.html', 'ASML Automation Leadership', 'ASML 自動化測試帶隊'),
        ('trend-support-case.html', 'Trend Micro Incident & Support', 'Trend Micro 客戶事件排查'),
        ('dlp-case.html', 'DLP Compatibility & Perf', 'DLP 相容性與效能'),
        ('btse-case.html', 'BTSE CEX Product Quality', 'BTSE 交易所產品品質'),
    )),
    ('Leadership & resumes (3)', '帶隊與履歷（3）', True, (
        ('how-i-lead-qa.html', 'How I lead QA', '我怎麼帶 QA 團隊'),
        ('resume-qa-lead.html', 'QA Lead resume', 'QA Lead 履歷'),
        ('resume.html', 'Senior QA resume', '資深 QA 履歷'),
    )),
    ('Projects & contact (4)', '實作與聯絡（4）', False, (
        ('index.html#cex-lab', 'CEX Market Data Lab', 'CEX 市場資料測試 Lab'),
        ('test-status/', 'QA Decision Desk', 'QA 決策儀表板'),
        ('quality-gate/', 'Multi-Agent Quality Gate', '多 Agent 品質關卡'),
        ('index.html#advisory', 'Advisory & contact', '顧問諮詢與聯絡'),
    )),
)

RELATED_LINKS = {
    'asml-case.html': (
        ('how-i-lead-qa.html', 'Leadership matrix', '帶隊方式', 'How I lead QA', '我怎麼帶 QA 團隊',
         'People, process, quality, and stakeholder practices across ASML and Trend Micro.',
         '整理 ASML 與 Trend Micro 在人員、流程、品質與利害關係人上的做法。'),
        ('resume-qa-lead.html', 'Resume', '履歷', 'QA Lead resume', 'QA Lead 履歷',
         'Concise English resume tailored for QA Lead and automation leadership roles.',
         '針對 QA Lead 與自動化團隊帶領職缺整理的精簡英文履歷。'),
    ),
    'trend-support-case.html': (
        ('dlp-case.html', 'Case study', '工作案例', 'DLP Compatibility & Perf', 'DLP 相容性與效能',
         'Chrome update monitoring, supported-site scanning, and diagnostic intake guide.',
         'Chrome 更新監測、支援網站清單掃描與診斷資料收件指南。'),
        ('how-i-lead-qa.html', 'Leadership matrix', '帶隊方式', 'How I lead QA', '我怎麼帶 QA 團隊',
         'People, process, quality, and stakeholder practices across ASML and Trend Micro.',
         '整理 ASML 與 Trend Micro 在人員、流程、品質與利害關係人上的做法。'),
    ),
    'btse-case.html': (
        ('index.html#cex-lab', 'Personal project', '個人專案', 'CEX Market Data Lab', 'CEX 市場資料測試 Lab',
         'Python/pytest checks for public market-data snapshots, sequence gaps, and order-book invariants.',
         '使用 Python／pytest 檢查公開市場資料快照、序號缺漏與訂單簿不變量。'),
        ('test-status/', 'Dashboard', '測試儀表板', 'QA Decision Desk', 'QA 決策儀表板',
         'Consolidates test evidence, release verdicts, freshness, and explicit Unknown states.',
         '集中呈現測試紀錄、發布判定、資料時效與尚未確認項目（Unknown）。'),
    ),
    'resume.html': (
        ('btse-case.html', 'Case study', '工作案例', 'BTSE CEX Product Quality', 'BTSE 交易所產品品質',
         'Financial-logic defect escalation across trading, referral commission, and conversion flows.',
         '涵蓋交易、推薦佣金與兌換流程的高嚴重度缺陷調查與升級案例。'),
        ('trend-support-case.html', 'Case study', '工作案例', 'Trend Micro Incident & Support', 'Trend Micro 客戶事件排查',
         'Live remote escalation RCA, hotfix validation, and external beta support.',
         '遠端即時事件排查（RCA）、hotfix 驗證與外部 Beta 支援案例。'),
    ),
    'resume-qa-lead.html': (
        ('how-i-lead-qa.html', 'Leadership matrix', '帶隊方式', 'How I lead QA', '我怎麼帶 QA 團隊',
         'People, process, quality, and stakeholder practices across ASML and Trend Micro.',
         '整理 ASML 與 Trend Micro 在人員、流程、品質與利害關係人上的做法。'),
        ('asml-case.html', 'Case study', '工作案例', 'ASML Automation Leadership', 'ASML 自動化測試帶隊',
         'Unattended normal-path workflow design and remote leadership of six automation engineers.',
         '規劃無人值守測試流程並遠端帶領 6 位自動化工程師的案例。'),
    ),
    'how-i-lead-qa.html': (
        ('asml-case.html', 'Case study', '工作案例', 'ASML Automation Leadership', 'ASML 自動化測試帶隊',
         'Unattended normal-path workflow design and remote leadership of six automation engineers.',
         '規劃無人值守測試流程並遠端帶領 6 位自動化工程師的案例。'),
        ('resume-qa-lead.html', 'Resume', '履歷', 'QA Lead resume', 'QA Lead 履歷',
         'Concise English resume tailored for QA Lead and automation leadership roles.',
         '針對 QA Lead 與自動化團隊帶領職缺整理的精簡英文履歷。'),
    ),
    'dlp-case.html': (
        ('trend-support-case.html', 'Case study', '工作案例', 'Trend Micro Incident & Support', 'Trend Micro 客戶事件排查',
         'Live remote escalation RCA, hotfix validation, and external beta support.',
         '遠端即時事件排查（RCA）、hotfix 驗證與外部 Beta 支援案例。'),
        ('how-i-lead-qa.html', 'Leadership matrix', '帶隊方式', 'How I lead QA', '我怎麼帶 QA 團隊',
         'People, process, quality, and stakeholder practices across ASML and Trend Micro.',
         '整理 ASML 與 Trend Micro 在人員、流程、品質與利害關係人上的做法。'),
    ),
}


def render_explorer(current_output):
    groups = []
    for label_en, label_zh, _default_open, items in EXPLORER_GROUPS:
        open_attr = ' open' if any(href == current_output for href, _, _ in items) else ''
        rows = []
        for href, text_en, text_zh in items:
            current_attr = ' aria-current="page" class="is-current"' if href == current_output else ''
            rows.append(
                f'<li><a href="{escape(href)}"{current_attr}'
                f' data-en="{escape(text_en)}" data-zh="{escape(text_zh)}">{escape(text_en)}</a></li>'
            )
        groups.append(
            f'<details class="explorer-group"{open_attr}>'
            f'<summary data-en="{escape(label_en)}" data-zh="{escape(label_zh)}">{escape(label_en)}</summary>'
            f'<ul>{"".join(rows)}</ul></details>'
        )
    return (
        '<details class="explorer">\n'
        '        <summary class="eyebrow" data-en="Explore" data-zh="全站導覽">Explore</summary>\n'
        '        <nav aria-label="Explore site" data-label-en="Explore site" data-label-zh="全站導覽">\n'
        f'          {"".join(groups)}\n'
        '        </nav>\n'
        '      </details>'
    )


def render_related(current_output):
    items = RELATED_LINKS.get(current_output, ())
    if not items:
        return ''
    cards = []
    for href, kind_en, kind_zh, title_en, title_zh, desc_en, desc_zh in items:
        cards.append(
            f'<a class="related-card" href="{escape(href)}">'
            f'<span class="related-kind" data-en="{escape(kind_en)}" data-zh="{escape(kind_zh)}">{escape(kind_en)}</span>'
            f'<span class="related-title" data-en="{escape(title_en)} →" data-zh="{escape(title_zh)} →">{escape(title_en)} →</span>'
            f'<span class="related-desc" data-en="{escape(desc_en)}" data-zh="{escape(desc_zh)}">{escape(desc_en)}</span>'
            '</a>'
        )
    return (
        '<section class="related-reading" aria-label="Related reading" data-label-en="Related reading" data-label-zh="相關延伸閱讀">\n'
        '          <p class="eyebrow" data-en="Related reading" data-zh="相關延伸閱讀">Related reading</p>\n'
        f'          <div class="related-grid">{"".join(cards)}</div>\n'
        '        </section>'
    )


def replace_generated_block(html, marker_name, replacement):
    pattern = re.compile(
        rf'([ \t]*)<!-- BEGIN:GENERATED:{re.escape(marker_name)} -->.*?<!-- END:GENERATED:{re.escape(marker_name)} -->',
        re.DOTALL,
    )
    matches = list(pattern.finditer(html))
    if len(matches) != 1:
        raise ValueError(f'Expected exactly one {marker_name} marker pair')
    return pattern.sub(
        lambda m: (
            f'{m.group(1)}<!-- BEGIN:GENERATED:{marker_name} -->\n'
            f'{m.group(1)}{replacement}\n'
            f'{m.group(1)}<!-- END:GENERATED:{marker_name} -->'
        ),
        html,
    )


def sync_inner_page(root, filename):
    html = (root / filename).read_text(encoding='utf-8-sig')
    html = replace_generated_block(html, 'EXPLORER', render_explorer(filename))
    html = replace_generated_block(html, 'RELATED', render_related(filename))
    return html


def sync_index_dates(html, date_str):
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date_str):
        raise ValueError(f'Invalid date format (expected YYYY-MM-DD): {date_str}')
    year = date_str[:4]
    html = replace_generated_block(
        html,
        'WORK_UPDATED',
        f'<p class="work-updated fade" data-en="Last updated {date_str}" data-zh="最後更新 {date_str}">Last updated {date_str}</p>',
    )
    html = replace_generated_block(
        html,
        'FOOTER_YEAR',
        f'<p>© {year} William Lu</p>',
    )
    html = replace_generated_block(
        html,
        'FOOTER_UPDATED',
        f'<p data-en="Last updated {date_str}" data-zh="最後更新 {date_str}">Last updated {date_str}</p>',
    )
    return html


def parser():
    if MarkdownIt is None:
        raise SystemExit('Missing markdown-it-py in this Python environment. Use the existing host environment; no packages were installed.')
    return MarkdownIt('commonmark', {'html': False, 'breaks': False}).enable('table')


def split_source(text, bilingual):
    lines = text.splitlines()
    if not lines or not lines[0].startswith('# '):
        raise ValueError('Source must start with one H1 title')
    title = lines[0][2:]
    body = '\n'.join(lines[1:]).strip()
    if not bilingual:
        return title, '', {'en': body}
    if body.count('## English\n') != 1 or body.count('## 繁體中文\n') != 1:
        raise ValueError('Expected exactly one English and one Traditional Chinese section')
    metadata, rest = body.split('## English\n')
    english, chinese = rest.split('## 繁體中文\n')
    if not english.strip() or not chinese.strip():
        raise ValueError('Both languages need content')
    return title, metadata.strip(), {'en': english.strip(), 'zh': chinese.strip()}


def render_markdown(text, lang, case=False, preserve_lines=False):
    # Footnotes/directives are not part of this renderer contract. Do not silently
    # flatten these future additions into text that looks like working Markdown.
    if re.search(r'^\s*(?:\[\^[^]]+\]:|:::|!\[)', text, re.M):
        raise ValueError('Unsupported footnote, directive or image in public source')
    md = parser()
    md.options['breaks'] = preserve_lines
    tokens = md.parse(text)
    toc = []
    count = 0
    for i, token in enumerate(tokens):
        if token.type in ('heading_open', 'heading_close'):
            level = int(token.tag[1:])
            if level < (3 if case else 2):
                raise ValueError('Unexpected heading level in source body')
            token.tag = f'h{level - 1 if case else level}'
            if token.type == 'heading_open':
                count += 1
                target = f'{lang}-section-{count}'
                token.attrSet('id', target)
                if token.tag == 'h2':
                    toc.append((target, tokens[i + 1].content))
        if token.children:
            for child in token.children:
                if child.type == 'link_open':
                    href = child.attrGet('href')
                    child.attrSet('href', LINKS.get(href, href))
        if token.type == 'th_open':
            token.attrSet('scope', 'col')
    rendered = md.renderer.render(tokens, md.options, {})
    label = 'Scrollable evidence table' if lang == 'en' else '可橫向捲動的案例表格'
    hint = 'Scroll horizontally to read all columns →' if lang == 'en' else '左右捲動，閱讀完整欄位 →'
    rendered = rendered.replace('<table>', f'<div class="table-evidence" data-scroll-hint="{hint}"><div class="table-scroll" role="region" tabindex="0" aria-label="{label}"><table>')
    rendered = rendered.replace('</table>', '</table></div></div>')
    return rendered, toc


def build_page(root, source, output, chinese_title):
    raw = (root / source).read_text(encoding='utf-8-sig')
    title, metadata, bodies = split_source(raw, chinese_title is not None)
    navs, articles = [], []
    for lang, body in bodies.items():
        html, toc = render_markdown(body, lang, case=chinese_title is not None)
        hidden = ' hidden' if lang == 'zh' else ''
        language = 'zh-Hant' if lang == 'zh' else 'en'
        links = ''.join(f'<li><a href="#{target}">{escape(label)}</a></li>' for target, label in toc)
        navs.append(f'<ol data-language="{lang}" lang="{language}"{hidden}>{links}</ol>')
        articles.append(f'<div class="source-body" data-source-body="{lang}" data-language="{lang}" lang="{language}"{hidden}>{html}</div>')
    meta_html = render_markdown(metadata, 'en', preserve_lines=True)[0] if metadata else ''
    if meta_html:
        meta_html = f'<div class="provenance" lang="en" data-source-meta>{meta_html}</div>'
    toggle = '<button id="langBtn" type="button" aria-label="切換為繁體中文">中文</button>' if chinese_title else '<span class="language-note">English resume</span>'
    template = (root / 'scripts/templates/portfolio-page.html').read_text(encoding='utf-8')
    # Dependency fingerprint includes shared assets and renderer version so a
    # --check also detects a stale build after layout/toolchain changes.
    digest = hashlib.sha256()
    for name in [source, 'scripts/build_portfolio_pages.py', 'scripts/templates/portfolio-page.html', 'assets/portfolio-pages.css', 'assets/portfolio-pages.js']:
        digest.update((root / name).read_text(encoding='utf-8-sig').encode('utf-8'))
    digest.update(version('markdown-it-py').encode())
    if chinese_title:
        page_title, kind, kind_zh = title, 'Case study', '工作案例'
    elif output == 'resume-qa-lead.html':
        page_title, kind, kind_zh = 'QA Lead Resume', 'QA Lead resume', 'QA Lead resume'
    else:
        page_title, kind, kind_zh = 'Public QA Resume', 'Public QA resume', 'Public QA resume'
    return Template(template).substitute(
        title=escape(title), title_zh=escape(chinese_title or title),
        page_title=escape(page_title),
        kind=kind,
        kind_zh=kind_zh,
        bilingual='true' if chinese_title else 'false', toggle=toggle,
        provenance=meta_html, navigation='\n'.join(navs), content='\n'.join(articles),
        explorer=render_explorer(output), related=render_related(output),
        source=escape(SOURCE_BASE + source), digest=digest.hexdigest(),
    )


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--check', action='store_true')
    cli.add_argument('--stamp-public', metavar='PATH', help='Stamp an index.html copy in-place without rebuilding pages')
    cli.add_argument('--date', metavar='YYYY-MM-DD', help='Date string for --stamp-public (or optional override for default build)')
    args = cli.parse_args(argv)
    if args.stamp_public:
        if not args.date:
            print('Build failed: --stamp-public requires --date YYYY-MM-DD', file=sys.stderr)
            return 1
        target = Path(args.stamp_public)
        try:
            html = target.read_text(encoding='utf-8-sig')
            stamped = sync_index_dates(html, args.date)
            target.write_bytes(stamped.encode('utf-8'))
        except (OSError, ValueError) as exc:
            print(f'Build failed: {exc}', file=sys.stderr)
            return 1
        print(f'Stamped {target} with {args.date}')
        return 0
    # Complete all renders first: a bad source cannot partially refresh output.
    date_str = args.date or SITE_LAST_UPDATED
    try:
        pages = [(output, build_page(ROOT, source, output, zh)) for source, output, zh in PAGES]
        synced = [(name, sync_inner_page(ROOT, name)) for name in SYNCED_INNER_PAGES]
        index_html = (ROOT / 'index.html').read_text(encoding='utf-8-sig')
        synced.append(('index.html', sync_index_dates(index_html, date_str)))
    except (OSError, ValueError) as exc:
        print(f'Build failed: {exc}', file=sys.stderr)
        return 1
    outputs = pages + synced
    stale = []
    for output, html in outputs:
        path = ROOT / output
        if args.check:
            if not path.exists() or path.read_text(encoding='utf-8-sig') != html:
                stale.append(output)
        else:
            path.write_bytes(html.encode('utf-8'))
    if stale:
        print('Stale or missing: ' + ', '.join(stale), file=sys.stderr)
        return 1
    print(f'{"Checked" if args.check else "Built"} {len(pages)} portfolio pages and synced {len(synced)} files')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
