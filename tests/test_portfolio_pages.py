"""Source fidelity and reader journeys for the generated public pages."""
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import re
import shutil
from urllib.parse import urlparse

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('portfolio_build', ROOT / 'scripts/build_portfolio_pages.py')
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def normalized(text):
    return re.sub(r'\s+', '', text)


def plain(html):
    parser = Text()
    parser.feed(html)
    return normalized(''.join(parser.parts))


@pytest.mark.parametrize('source,output,zh', build.PAGES)
def test_every_source_block_is_preserved(browser, site_url, source, output, zh):
    title, metadata, bodies = build.split_source((ROOT / source).read_text(encoding='utf-8'), zh is not None)
    page = browser.new_page()
    page.goto(f'{site_url}/{output}')
    assert page.locator('h1').count() == 1
    assert page.locator('h1').inner_text() == title
    # Compare ALL rendered text, including every table cell, to an unmodified
    # Markdown render. Not a keyword-only claim check.
    for lang, body in bodies.items():
        expected = plain(build.parser().render(body))
        actual = page.locator(f'[data-source-body="{lang}"]').text_content()
        assert normalized(actual) == expected
    if metadata:
        assert normalized(page.locator('[data-source-meta]').text_content()) == plain(build.parser().render(metadata))
    assert page.locator(f'.source-link[href="{build.SOURCE_BASE}{source}"]').count() == 1
    page.close()


def test_renderer_preserves_structure_and_escapes_markup():
    html, toc = build.render_markdown('## Heading\n\nA **bold** & `code` [link](https://example.com). <script>alert(1)</script>\n\n| A | B |\n|---|---|\n| One | Two |\n\n1. First\n2. Second', 'en')
    assert '<strong>bold</strong>' in html
    assert '<code>code</code>' in html
    assert '&lt;script&gt;' in html and '<script>' not in html
    assert '<th scope="col">A</th>' in html
    assert '<td>Two</td>' in html and '<ol>' in html
    assert toc == [('en-section-1', 'Heading')]
    unsafe, _ = build.render_markdown('[bad](javascript:alert(1))', 'en')
    assert 'href="javascript:' not in unsafe


@pytest.mark.parametrize('width', [320, 390, 1440])
@pytest.mark.parametrize('output', ['btse-case.html', 'asml-case.html', 'trend-support-case.html'])
def test_metadata_fields_and_navigation_do_not_run_together(browser, site_url, width, output):
    page = browser.new_page(viewport={'width': width, 'height': 900})
    page.goto(f'{site_url}/{output}')
    lines = page.locator('[data-source-meta]').inner_text().splitlines()
    assert any(line.startswith('Period:') for line in lines)
    assert any(line.startswith(('Role:', 'Roles:')) for line in lines)
    assert any(line.startswith('Public navigation:') for line in lines)
    for link in page.locator('[data-source-meta] a').all():
        assert link.evaluate('(el) => el.getClientRects().length') == 1
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.close()


@pytest.mark.parametrize('width', [390, 1440])
@pytest.mark.parametrize('lang', ['en', 'zh-Hant'])
def test_published_case_journeys_preserve_language(browser, site_url, width, lang):
    context = browser.new_context(viewport={'width': width, 'height': 900})
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(site_url)
    if page.locator('html').get_attribute('lang') != lang:
        page.locator('#langBtn').click()
    assert page.locator('a[href="resume.html"]').count() == 1
    assert page.locator('.review-banner, .experience-strip, .full-notes').count() == 0
    for filename in ['btse-case.html', 'asml-case.html', 'trend-support-case.html', 'dlp-case.html']:
        page.locator(f'#evidence .hcase a[href="{filename}"]').click()
        assert page.locator('html').get_attribute('lang') == lang
        if filename != 'dlp-case.html':
            selected = 'en' if lang == 'en' else 'zh'
            assert page.locator(f'[data-source-body="{selected}"]').is_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.reload()
        assert page.locator('html').get_attribute('lang') == lang
        page.locator('footer a[href="index.html#evidence"]').click()
        assert page.locator('html').get_attribute('lang') == lang
    assert not errors
    context.close()


@pytest.mark.parametrize('bad', ['[^note]: Hidden footnote', ':::note', '![image](asset.png)'])
def test_unsupported_source_fails_explicitly(bad):
    with pytest.raises(ValueError):
        build.render_markdown(bad, 'en')


def test_check_detects_source_drift_and_never_writes(tmp_path, monkeypatch):
    synced_names = list(build.SYNCED_INNER_PAGES) + ['index.html']
    names = [p[0] for p in build.PAGES] + synced_names + ['scripts/build_portfolio_pages.py', 'scripts/templates/portfolio-page.html', 'assets/portfolio-pages.css', 'assets/portfolio-pages.js']
    for name in names:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    assert build.main([]) == 0
    all_outputs = [p[1] for p in build.PAGES] + synced_names
    before = {p: (tmp_path / p).read_bytes() for p in all_outputs}
    mtimes = {p: (tmp_path / p).stat().st_mtime_ns for p in all_outputs}
    assert build.main(['--check']) == 0
    assert mtimes == {p: (tmp_path / p).stat().st_mtime_ns for p in all_outputs}
    assert build.main([]) == 0
    assert before == {p: (tmp_path / p).read_bytes() for p in all_outputs}
    # Git checkouts may use CRLF; semantic inputs and build fingerprints stay stable.
    for name in names:
        path = tmp_path / name
        path.write_bytes(path.read_text(encoding='utf-8').replace('\n', '\r\n').encode('utf-8'))
    assert build.main(['--check']) == 0
    after_crlf = {p: (tmp_path / p).read_bytes() for p in all_outputs}
    # Tampering with a synced explorer link triggers drift without writing files.
    dlp_path = tmp_path / 'dlp-case.html'
    dlp_orig = dlp_path.read_bytes()
    dlp_path.write_text(dlp_path.read_text(encoding='utf-8').replace('ASML Automation Leadership', 'Tampered ASML'), encoding='utf-8')
    dlp_tampered = dlp_path.read_bytes()
    assert build.main(['--check']) == 1
    assert dlp_path.read_bytes() == dlp_tampered
    dlp_path.write_bytes(dlp_orig)
    # Tampering with a synced reading-meta block triggers drift without writing files.
    dlp_orig = dlp_path.read_bytes()
    dlp_path.write_text(dlp_path.read_text(encoding='utf-8').replace('min read', '99 min read', 1), encoding='utf-8')
    dlp_meta_tampered = dlp_path.read_bytes()
    assert build.main(['--check']) == 1
    assert dlp_path.read_bytes() == dlp_meta_tampered
    dlp_path.write_bytes(dlp_orig)
    # Tampering with index.html updated date triggers drift without writing files.
    index_path = tmp_path / 'index.html'
    index_orig = index_path.read_bytes()
    index_path.write_text(index_path.read_text(encoding='utf-8').replace(build.SITE_LAST_UPDATED, '1999-01-01', 1), encoding='utf-8')
    index_tampered = index_path.read_bytes()
    assert build.main(['--check']) == 1
    assert index_path.read_bytes() == index_tampered
    index_path.write_bytes(index_orig)
    source = tmp_path / build.PAGES[0][0]
    source.write_text(source.read_text(encoding='utf-8') + '\nAdditional source paragraph.\n', encoding='utf-8')
    assert build.main(['--check']) == 1
    assert after_crlf == {p: (tmp_path / p).read_bytes() for p in all_outputs}
    source.unlink()
    assert build.main([]) == 1
    assert after_crlf == {p: (tmp_path / p).read_bytes() for p in all_outputs}


def test_repo_pages_match_build_check():
    assert build.main(['--check']) == 0


def test_stamp_public_updates_dates_in_copy(tmp_path):
    target = tmp_path / 'index.html'
    shutil.copyfile(ROOT / 'index.html', target)
    assert build.main(['--stamp-public', str(target), '--date', '2028-05-19']) == 0
    stamped = target.read_text(encoding='utf-8')
    assert '© 2028 William Lu' in stamped
    assert 'Last updated 2028-05-19' in stamped
    assert '最後更新 2028-05-19' in stamped

    pub = tmp_path / 'public'
    pub.mkdir()
    for name in ('index.html', 'asml-case.html', 'dlp-case.html', 'resume.html'):
        shutil.copyfile(ROOT / name, pub / name)
    assert build.main(['--stamp-public', str(pub), '--date', '2029-11-03']) == 0
    assert '© 2029 William Lu' in (pub / 'index.html').read_text(encoding='utf-8')
    for name in ('asml-case.html', 'dlp-case.html', 'resume.html'):
        inner = (pub / name).read_text(encoding='utf-8')
        assert 'Updated 2029-11-03' in inner
        assert '更新 2029-11-03' in inner


@pytest.mark.parametrize('source,output,zh', build.PAGES)
@pytest.mark.parametrize('width', [320, 390, 768, 1440])
def test_reading_layout_language_links_and_no_external_requests(browser, site_url, source, output, zh, width):
    context = browser.new_context(viewport={'width': width, 'height': 900})
    page = context.new_page()
    errors, requests = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: requests.append(request.url))
    assert page.goto(f'{site_url}/{output}').ok
    for language in (['en', 'zh-Hant'] if zh else ['en']):
        assert page.locator('html').get_attribute('lang') == language
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert page.locator('h1').is_visible()
        if page.locator('.contents').get_attribute('open') is None:
            page.locator('.contents summary').click()
        links = page.locator('.contents ol:visible a')
        links.last.click()
        target = links.last.get_attribute('href')
        assert page.locator(target).is_visible()
        if language == 'en' and zh:
            page.locator('#langBtn').click()
            page.reload()
            assert page.title().startswith(zh)
    assert errors == []
    assert all(urlparse(url).netloc == urlparse(site_url).netloc for url in requests)
    # Verify every local anchor/destination, without contacting third parties.
    for href in page.locator('a[href]').evaluate_all('(els) => els.map(el => el.getAttribute("href"))'):
        parsed = urlparse(href)
        if parsed.scheme:
            continue
        if not parsed.path:
            assert page.locator(f'[id="{parsed.fragment}"]').count() == 1
        else:
            assert context.request.get(f'{site_url}/{parsed.path}').ok
    page.locator('footer a[href="index.html#evidence"]').click()
    assert page.locator('#evidence').is_visible()
    assert page.locator('html').get_attribute('lang') == ('zh-Hant' if zh else 'en')
    context.close()


def test_home_destinations_and_mobile_baseline(browser, site_url):
    baseline = json.loads((ROOT / 'test-records/2026-09-21-portfolio-case-reading/baseline/metrics.json').read_text())
    context = browser.new_context(viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
    page = context.new_page()
    page.goto(site_url)
    for lang in ['en', 'zh']:
        assert page.locator('#asml-evidence').bounding_box()['y'] <= baseline[f'index-390-{lang}'] + 1
        cta = page.locator('.ctas').bounding_box()
        assert cta['y'] + cta['height'] <= 844
        assert page.locator('.experiments').count() == 0
        if lang == 'en':
            page.locator('#langBtn').click()
    for selector, dest in [('#btse-evidence a[href="btse-case.html"]', 'btse-case.html'), ('#support-evidence a[href="trend-support-case.html"]', 'trend-support-case.html'), ('#asml-evidence a[href="asml-case.html"]', 'asml-case.html'), ('.ctas a[href="resume.html"]', 'resume.html')]:
        page.goto(site_url)
        page.locator(selector).click()
        assert page.url.endswith(dest)
        page.locator('footer a[href="index.html#evidence"]').click()
        assert page.locator('html').get_attribute('lang') == 'zh-Hant'
    page.set_viewport_size({'width': 320, 'height': 900})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    context.close()


@pytest.mark.parametrize('output', [p[1] for p in build.PAGES])
def test_keyboard_zoom_and_javascript_disabled(browser, site_url, output):
    context = browser.new_context(viewport={'width': 1280, 'height': 900})
    page = context.new_page()
    page.goto(f'{site_url}/{output}')
    page.keyboard.press('Tab')
    assert page.locator('.skip-link').evaluate('(el) => el === document.activeElement')
    assert page.locator('.skip-link').evaluate('(el) => getComputedStyle(el).outlineStyle') != 'none'
    page.keyboard.press('Enter')
    # CSS zoom is an explicit 200% layout smoke check, not a real-device claim.
    page.evaluate("document.body.style.zoom = '2'")
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    button = page.locator('#langBtn')
    if button.count():
        button.focus()
        page.keyboard.press('Enter')
        assert page.locator('html').get_attribute('lang') == 'zh-Hant'
    context.close()
    nojs = browser.new_context(java_script_enabled=False)
    page = nojs.new_page()
    assert page.goto(f'{site_url}/{output}').ok
    assert page.locator('[data-source-body="en"]').is_visible()
    assert page.locator('.source-link').is_visible()
    nojs.close()


def test_english_resume_does_not_overwrite_chinese_preference(browser, site_url):
    context = browser.new_context()
    context.add_init_script("localStorage.setItem('wl-lang', 'zh')")
    page = context.new_page()
    page.goto(f'{site_url}/resume.html')
    assert page.locator('html').get_attribute('lang') == 'en'
    assert page.locator('#langBtn').count() == 0
    assert page.evaluate("localStorage.getItem('wl-lang')") == 'zh'
    context.close()


def test_reading_meta_renders_on_all_inner_pages(browser, site_url):
    pages = [
        ('asml-case.html', True),
        ('btse-case.html', True),
        ('trend-support-case.html', True),
        ('dlp-case.html', True),
        ('how-i-lead-qa.html', True),
        ('resume.html', False),
        ('resume-qa-lead.html', False),
    ]
    context = browser.new_context(viewport={'width': 1280, 'height': 900})
    page = context.new_page()
    for output, bilingual in pages:
        page.goto(f'{site_url}/{output}', wait_until='networkidle')
        rt = page.locator('.reading-meta .reading-time').inner_text()
        ru = page.locator('.reading-meta .reading-updated').inner_text()
        assert re.fullmatch(r'\d+ min read', rt), f'{output}: {rt}'
        assert re.fullmatch(r'Updated \d{4}-\d{2}-\d{2}', ru), f'{output}: {ru}'
        if bilingual:
            page.locator('#langBtn').click()
            rt_zh = page.locator('.reading-meta .reading-time').inner_text()
            ru_zh = page.locator('.reading-meta .reading-updated').inner_text()
            assert re.fullmatch(r'約 \d+ 分鐘閱讀', rt_zh), f'{output}: {rt_zh}'
            assert re.fullmatch(r'更新 \d{4}-\d{2}-\d{2}', ru_zh), f'{output}: {ru_zh}'
            page.locator('#langBtn').click()
    context.close()


def test_theme_persists_across_home_cases_and_english_resume(browser, site_url):
    context = browser.new_context(viewport={'width': 1280, 'height': 900})
    page = context.new_page()
    page.goto(site_url, wait_until='networkidle')
    page.locator('#langBtn').click()
    page.locator('#themeBtn').click()
    assert page.locator('html').get_attribute('lang') == 'zh-Hant'
    assert page.locator('html').get_attribute('data-theme') == 'light'

    page.goto(f'{site_url}/asml-case.html', wait_until='networkidle')
    assert page.locator('html').get_attribute('lang') == 'zh-Hant'
    assert page.locator('html').get_attribute('data-theme') == 'light'
    assert page.evaluate('getComputedStyle(document.body).backgroundColor') == 'rgb(246, 248, 247)'

    page.goto(f'{site_url}/resume.html', wait_until='networkidle')
    assert page.locator('html').get_attribute('lang') == 'en'
    assert page.locator('html').get_attribute('data-theme') == 'light'
    assert page.evaluate("localStorage.getItem('wl-lang')") == 'zh'

    page.locator('#themeBtn').click()
    assert page.locator('html').get_attribute('data-theme') is None
    page.reload(wait_until='networkidle')
    assert page.locator('html').get_attribute('data-theme') is None
    assert page.evaluate("localStorage.getItem('wl-lang')") == 'zh'

    page.goto(site_url, wait_until='networkidle')
    assert page.locator('html').get_attribute('lang') == 'zh-Hant'
    assert page.locator('html').get_attribute('data-theme') is None
    context.close()
