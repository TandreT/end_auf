import pytest
import os
import aiohttp
from unittest.mock import patch
from image_handler import crop_image, process_image_with_flux, get_image

def test_crop_image(tmp_path):
    from PIL import Image

    # Create test image
    img_path = str(tmp_path / "test.jpg")
    img = Image.new('RGB', (100, 100), color = 'red')
    img.save(img_path)

    # Crop 10%
    cropped_path = crop_image(img_path, pct=10)

    assert cropped_path == img_path

    # Verify dimensions
    cropped_img = Image.open(cropped_path)
    assert cropped_img.height == 90 # 100 - (100 * 0.1)

@pytest.mark.asyncio
async def test_process_image_with_flux(monkeypatch):
    class MockResponse:
        async def __aenter__(self): return self
        async def __aexit__(self, exc_type, exc, tb): pass
        async def read(self):
            return b"fake_image_data"
        @property
        def status(self):
            return 200

    class MockClientSession:
        async def __aenter__(self): return self
        async def __aexit__(self, exc_type, exc, tb): pass

        def post(self, url, **kwargs):
            return MockResponse()

    monkeypatch.setattr("aiohttp.ClientSession", MockClientSession)

    # Needs auth token
    import auth_huggingface
    monkeypatch.setattr("auth_huggingface.get_huggingface_token", lambda: "fake_token")

    result = await process_image_with_flux("dummy_path")
    assert result is not None
    assert "flux_" in result

    if os.path.exists(result):
        os.remove(result)

@pytest.mark.asyncio
async def test_get_image(monkeypatch):
    async def mock_download_image(url):
        return "downloaded.jpg"

    async def mock_generate_image(prompt):
        return "generated.jpg"

    monkeypatch.setattr("image_handler.download_image", mock_download_image)
    monkeypatch.setattr("image_handler.generate_image_hf", mock_generate_image)

    # Test with URL
    result = await get_image("http://test.com/img.jpg", "Title")
    assert result == "downloaded.jpg"

    # Test fallback to generation
    result2 = await get_image(None, "Title")
    assert result2 == "generated.jpg"
