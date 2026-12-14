import json
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ('bash', 'rsync', 'jq')),
    reason='the documentation versioning script requires bash, rsync and jq',
)
@pytest.mark.parametrize('expected_urls', [
    {
        'v3.9.2': '/versions/v3.9.2/',
        'v3.10.0': '/',
        'dev': '/versions/dev/',
        'v4.0.0rc1': '/versions/v4.0.0rc1/',
    },
    {'dev': '/versions/dev/'},
], ids=['multi-digit-release', 'dev-only'])
def test_docs_version_picker(tmp_path, expected_urls):
    html = tmp_path / '_build' / 'html'
    for version in expected_urls:
        build = html / 'versions' / version
        build.mkdir(parents=True)
        (build / 'index.html').write_text(version)

    docs = Path(__file__).resolve().parents[2] / 'docs'
    subprocess.run(['bash', docs / 'setup_versioning.sh'], cwd=tmp_path,
                   check=True)

    switcher = json.loads((html / '_static' / 'versions.json').read_text())
    urls = {entry['version']: entry['url'] for entry in switcher}
    assert urls == expected_urls
    for entry in switcher:
        version = entry['version']
        is_stable = expected_urls[version] == '/'
        assert entry['preferred'] is is_stable
        expected_name = f'{version} (stable)' if is_stable else version
        assert entry['name'] == expected_name
        page = html / entry['url'].strip('/') / 'index.html'
        assert page.read_text() == version
