"""
ThepressBot Pro — Advanced Anti-Detection Browser Factory
Handles stealth initialization, hardware fingerprint spoofing, and noise injection.
"""
import os
import random
import asyncio
from typing import Dict, Any, Optional, List
from playwright.async_api import async_playwright, BrowserContext, Page
from config import config

# ─── Advanced Anti-Detection Init Script ────────────────────────
# This script is injected into every page BEFORE any other script runs.
_ADVANCED_STEALTH_SCRIPT = """
(function() {
    // 1. Basic Stealth (Hide Webdriver)
    Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
    
    // 2. Hardware Fingerprint Spoofing
    Object.defineProperty(navigator, 'hardwareConcurrency', {get: () => 20});
    Object.defineProperty(navigator, 'deviceMemory', {get: () => 8});
    
    // 3. WebRTC Leak Protection
    const ignore = () => {};
    window.RTCPeerConnection = function() { return { createDataChannel: ignore, createOffer: ignore, setRemoteDescription: ignore }; };
    
    // 4. Canvas Noise Injection (Prevents Canvas Fingerprinting)
    const originalToDataURL = HTMLCanvasElement.prototype.toDataURL;
    HTMLCanvasElement.prototype.toDataURL = function(type) {
        const ctx = this.getContext('2d');
        if (ctx) {
            // Add invisible noise
            const imageData = ctx.getImageData(0, 0, 1, 1);
            imageData.data[0] = imageData.data[0] ^ 1; 
            ctx.putImageData(imageData, 0, 0);
        }
        return originalToDataURL.apply(this, arguments);
    };

    // 5. AudioContext Noise Injection
    const originalGetChannelData = AudioBuffer.prototype.getChannelData;
    AudioBuffer.prototype.getChannelData = function() {
        const data = originalGetChannelData.apply(this, arguments);
        for (let i = 0; i < data.length; i += 100) {
            data[i] += Math.random() * 0.0000001; // Tiny noise
        }
        return data;
    };

    // 6. WebGL Rendering Spoofing
    const getParameter = WebGLRenderingContext.prototype.getParameter;
    WebGLRenderingContext.prototype.getParameter = function(parameter) {
        // UNMASKED_VENDOR_WEBGL
        if (parameter === 37445) return 'Google Inc. (Intel)';
        // UNMASKED_RENDERER_WEBGL
        if (parameter === 37446) return 'ANGLE (Intel, Intel(R) UHD Graphics 630 Direct3D11)';
        return getParameter.apply(this, arguments);
    };

    // 7. Screen Resolution & Window Bounds
    const screenOverrides = {
        width: 1920,
        height: 1080,
        availWidth: 1920,
        availHeight: 1040,
        colorDepth: 24,
        pixelDepth: 24
    };
    Object.keys(screenOverrides).forEach(key => {
        Object.defineProperty(window.screen, key, {get: () => screenOverrides[key]});
    });

    // 8. Navigator Plugins & Languages
    Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
    
    // Chrome specific objects
    window.chrome = {
        runtime: {},
        loadTimes: function() {},
        csi: function() {},
        app: {}
    };

    // Final Touch: Port Scan Protection (Simple block for common detection ports)
    const originalFetch = window.fetch;
    window.fetch = function(url, options) {
        if (typeof url === 'string' && (url.includes('127.0.0.1') || url.includes('localhost'))) {
            return Promise.reject(new Error('Blocked for security'));
        }
        return originalFetch.apply(this, arguments);
    };
})();
"""

async def create_stealth_context(pw: Any, profile_dir: str, user_agent: Optional[str] = None) -> BrowserContext:
    """Creates a high-reliability browser context with anti-detection enabled."""
    
    # Custom UA with high version as requested
    ua = user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.7499.40 Safari/537.36"
    
    launch_args = [
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-infobars",
        "--disable-dev-shm-usage",
        "--window-position=0,0",
        "--disable-web-security",
        "--disable-webrtc", # Critical for IP protection
        "--disk-cache-size=10485760",
        "--disable-features=IsolateOrigins,site-per-process",
        "--disable-site-isolation-trials",
        "--hide-scrollbars",
        "--mute-audio"
    ]
    
    kwargs: Dict[str, Any] = {
        "headless": config.HEADLESS_MODE,
        "args": launch_args,
        "user_agent": ua,
        "viewport": {"width": 1920, "height": 1080},
        "ignore_default_args": ["--enable-automation"],
        "locale": "en-US",
        "timezone_id": "America/New_York",
        "permissions": ["geolocation", "notifications"],
        "bypass_csp": True
    }
    
    if config.PROXY and config.PROXY.get("server"):
        kwargs["proxy"] = {
            "server": config.PROXY["server"],
            "username": config.PROXY.get("username", ""),
            "password": config.PROXY.get("password", "")
        }
        
    context = await pw.chromium.launch_persistent_context(profile_dir, **kwargs)
    
    # Inject Advanced Stealth
    await context.add_init_script(_ADVANCED_STEALTH_SCRIPT)
    
    return context
