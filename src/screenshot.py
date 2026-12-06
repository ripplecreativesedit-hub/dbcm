"""
screenshot.py – Playwright screenshot taker & Article Hero Image extractor.
Strict requirement: Closes the browser immediately after taking the screenshot
to keep RAM usage low (< 200MB).
"""

import asyncio
import logging
from pathlib import Path
import httpx
from playwright.async_api import async_playwright
from config import DATA_DIR, LOGS_DIR

logging.basicConfig(
    filename=str(LOGS_DIR / "screenshot.log"),
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger(__name__)

SCREENSHOTS_DIR = DATA_DIR / "screenshots"
HERO_DIR = DATA_DIR / "hero_images"
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
HERO_DIR.mkdir(parents=True, exist_ok=True)


async def capture_source_assets_async(url: str, output_name: str) -> dict:
    """
    1. Launches headless Chromium.
    2. Extracts real article og:image / twitter:image.
    3. Captures a sleek desktop viewport screenshot of the headline & hero.
    4. Immediately terminates browser process.
    Returns: {"screenshot": Path | None, "hero_image": Path | None}
    """
    screenshot_path = SCREENSHOTS_DIR / f"{output_name}.png"
    hero_path = HERO_DIR / f"{output_name}_hero.jpg"
    results = {"screenshot": None, "hero_image": None}

    playwright = None
    browser = None
    try:
        playwright = await async_playwright().start()
        browser = await playwright.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--disable-extensions",
                "--js-flags=--max-old-space-size=256"
            ]
        )
        context = await browser.new_context(
            viewport={"width": 1280, "height": 720},
            device_scale_factor=1.5,
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        )
        page = await context.new_page()

        await page.goto(url, wait_until="domcontentloaded", timeout=15000)
        await asyncio.sleep(1.2)

        # 1. Take top-of-article screenshot
        await page.screenshot(path=str(screenshot_path), full_page=False)
        results["screenshot"] = screenshot_path
        logger.info(f"Captured screenshot -> {screenshot_path}")

        # 2. Extract OpenGraph or Twitter hero image
        og_image_url = await page.evaluate("""() => {
            const og = document.querySelector('meta[property="og:image"]');
            if (og && og.content) return og.content;
            const tw = document.querySelector('meta[name="twitter:image"]');
            if (tw && tw.content) return tw.content;
            const firstImg = document.querySelector('article img, main img, figure img');
            if (firstImg && firstImg.src) return firstImg.src;
            return null;
        }""")

        if og_image_url and og_image_url.startswith("http"):
            try:
                async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
                    resp = await client.get(og_image_url)
                    if resp.status_code == 200 and len(resp.content) > 5000:
                        with open(hero_path, "wb") as f:
                            f.write(resp.content)
                        results["hero_image"] = hero_path
                        logger.info(f"Downloaded real article hero image -> {hero_path}")
            except Exception as e:
                logger.warning(f"Could not download hero image ({og_image_url}): {e}")

    except Exception as e:
        logger.error(f"Error capturing source assets for {url}: {e}")
    finally:
        if browser:
            await browser.close()
        if playwright:
            await playwright.stop()

    return results


def capture_source_assets(url: str, output_name: str) -> dict:
    return asyncio.run(capture_source_assets_async(url, output_name))


# Backward compatibility
def capture_source_screenshot(url: str, output_name: str) -> Path | None:
    res = capture_source_assets(url, output_name)
    return res.get("screenshot")
