import pytest
from utils import clean_text, log

def test_clean_text():
    html = "<div><p>Test</p><script>alert('bad');</script></div>"
    result = clean_text(html)
    assert "Test" in result
    assert "alert('bad');" not in result

    html2 = "<h1>Header</h1><p>Body</p>"
    result = clean_text(html2)
    assert "Body" in result
