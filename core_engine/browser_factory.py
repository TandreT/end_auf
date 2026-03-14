import os
import json
import httpx
from playwright.async_api import async_playwright, BrowserContext
from core_engine.db_manager import WorkspaceDB

class BrowserFactory:
    def __init__(self, workspace_name: str, root_dir: str = "."):
        self.workspace_name = workspace_name
        self.root_dir = root_dir
        self.db = WorkspaceDB(workspace_name, root_dir)
        
        self.profile_dir = os.path.abspath(
            os.path.join(root_dir, "workspaces", workspace_name, "browser_profile")
        )
        os.makedirs(self.profile_dir, exist_ok=True)

    async def _get_proxy_geo_data(self, proxy_url: str) -> dict:
        """
        Հարցում է կատարում պրոքսիի միջոցով՝ պարզելու դրա իրական աշխարհագրական դիրքը:
        """
        print(f"[*] Analyzing proxy Geo-IP data...")
        try:
            # Հարցումը կատարում ենք հենց պրոքսիի միջոցով
            async with httpx.AsyncClient(proxy=proxy_url, timeout=10) as client:
                resp = await client.get("http://ip-api.com/json/")
                if resp.status_code == 200:
                    data = resp.json()
                    return {
                        "timezone": data.get("timezone", "America/New_York"),
                        "lat": data.get("lat", 40.7128),
                        "lon": data.get("lon", -74.0060),
                        "country": data.get("countryCode", "US")
                    }
        except Exception as e:
            print(f"[!] Proxy Geo-IP lookup failed: {e}. Using defaults.")
        return None

    def _generate_stealth_scripts(self, fp: dict) -> str:
        """
        Շերտ Բ: Enterprise Stealth - JS ներարկումներ
        """
        canvas_seed = fp.get('canvas_seed', 12345)
        webgl_vendor = fp.get('webgl_vendor', 'Google Inc. (Apple)')
        webgl_renderer = fp.get('webgl_renderer', 'ANGLE (Apple, ANGLE Metal Renderer: Apple M3)')
        audio_delta = fp.get('audio_delta', 0.0001)

        return f"""
        // 1. Մաքրել WebDriver և CDC հետքերը
        const scrubAutomation = () => {{
            const objectToInspect = window;
            const keys = Object.keys(objectToInspect);
            for (let i = 0; i < keys.length; i++) {{
                const key = keys[i];
                if (key.match(/cdc_[a-zA-Z0-9]/ig)) {{
                    delete objectToInspect[key];
                }}
            }}
            if (navigator.webdriver) {{
                delete Object.getPrototypeOf(navigator).webdriver;
            }}
        }};
        scrubAutomation();

        // 2. Իրական window.chrome օբյեկտ
        window.chrome = {{
            app: {{ isInstalled: false, InstallState: {{ DISABLED: 'disabled', INSTALLED: 'installed', NOT_INSTALLED: 'not_installed' }}, RunningState: {{ CANNOT_RUN: 'cannot_run', READY_TO_RUN: 'ready_to_run', RUNNING: 'running' }} }},
            runtime: {{ OnInstalledReason: {{ CHROME_UPDATE: 'chrome_update', INSTALL: 'install', SHARED_MODULE_UPDATE: 'shared_module_update', UPDATE: 'update' }}, OnRestartRequiredReason: {{ APP_UPDATE: 'app_update', OS_UPDATE: 'os_update', PERIODIC: 'periodic' }}, PlatformArch: {{ ARM: 'arm', ARM64: 'arm64', MIPS: 'mips', MIPS64: 'mips64', X86_32: 'x86-32', X86_64: 'x86-64' }}, PlatformOs: {{ ANDROID: 'android', CROS: 'cros', LINUX: 'linux', MAC: 'mac', OPENBSD: 'openbsd', WIN: 'win' }}, RequestUpdateCheckStatus: {{ NO_UPDATE: 'no_update', THROTTLED: 'throttled', UPDATE_AVAILABLE: 'update_available' }} }},
            csi: function() {{ return {{ startE: Date.now(), onloadT: Date.now() + 100, pageT: 100, tran: 15 }}; }},
            loadTimes: function() {{ return {{ requestTime: Date.now() / 1000, startLoadTime: Date.now() / 1000, commitLoadTime: Date.now() / 1000, finishDocumentLoadTime: Date.now() / 1000, finishLoadTime: Date.now() / 1000, firstPaintTime: Date.now() / 1000, firstPaintAfterLoadTime: 0, navigationType: "Other", wasFetchedViaSpdy: true, wasNpnNegotiated: true, npnNegotiatedProtocol: "h2", wasAlternateProtocolAvailable: false, connectionInfo: "h2" }}; }}
        }};

        // 3. WebGL Spoofing
        const getParameter = WebGLRenderingContext.prototype.getParameter;
        WebGLRenderingContext.prototype.getParameter = function(parameter) {{
            if (parameter === 37445) return '{webgl_vendor}';
            if (parameter === 37446) return '{webgl_renderer}';
            return getParameter.apply(this, arguments);
        }};

        // 4. Canvas Noise Injection
        const originalToDataURL = HTMLCanvasElement.prototype.toDataURL;
        HTMLCanvasElement.prototype.toDataURL = function() {{
            const context = this.getContext('2d');
            if (context) {{
                const shift = {canvas_seed % 10};
                context.fillStyle = `rgba(0, 0, 0, 0.0${{shift}})`;
                context.fillRect(0, 0, 1, 1);
            }}
            return originalToDataURL.apply(this, arguments);
        }};

        // 5. Hardware Spoofing
        Object.defineProperty(navigator, 'hardwareConcurrency', {{ get: () => 8 }});
        Object.defineProperty(navigator, 'deviceMemory', {{ get: () => 8 }});
        
        const originalGetChannelData = AudioBuffer.prototype.getChannelData;
        AudioBuffer.prototype.getChannelData = function() {{
            const results = originalGetChannelData.apply(this, arguments);
            if (results && results.length) {{
                results[0] += {audio_delta};
            }}
            return results;
        }};
        """

    async def create_stealth_context(self, playwright, headless: bool = False) -> BrowserContext:
        """
        Ստեղծում է ամբողջովին քողարկված և Geo-համապատասխանեցված կոնտեքստ:
        """
        fp = self.db.get_fingerprint()
        if not fp:
            raise ValueError(f"[ERROR] No fingerprint found for workspace: {self.workspace_name}")

        # 1. Geo-IP Matching
        proxy_url = fp.get("proxy")
        geo_data = await self._get_proxy_geo_data(proxy_url) if proxy_url else None

        tz_id = geo_data["timezone"] if geo_data else fp.get("timezone", "America/New_York")
        lat = geo_data["lat"] if geo_data else float(fp.get("location", "40.7128,-74.0060").split(',')[0])
        lon = geo_data["lon"] if geo_data else float(fp.get("location", "40.7128,-74.0060").split(',')[1])
        locale = f"en-{geo_data['country']}" if geo_data else fp.get("language", "en-US")

        # 2. Browser Context Setup
        screen_res = fp.get("screen_res", "1920x1080")
        width, height = map(int, screen_res.split('x'))

        args = [
            '--disable-blink-features=AutomationControlled',
            '--disable-infobars',
            '--no-sandbox',
            '--disable-setuid-sandbox',
            '--disable-webrtc'
        ]

        proxy_settings = {"server": proxy_url} if proxy_url else None

        print(f"[*] Launching Stealth Browser...")
        print(f"    - Proxy: {proxy_url if proxy_url else 'None'}")
        print(f"    - Geo: {tz_id} ({lat}, {lon})")
        print(f"    - Locale: {locale}")

        context = await playwright.chromium.launch_persistent_context(
            user_data_dir=self.profile_dir,
            headless=headless,
            user_agent=fp["user_agent"],
            viewport={"width": width, "height": height},
            locale=locale,
            timezone_id=tz_id,
            geolocation={"latitude": lat, "longitude": lon},
            permissions=["geolocation"],
            proxy=proxy_settings,
            args=args
        )

        # 3. Apply JS Stealth Layer
        stealth_js = self._generate_stealth_scripts(fp)
        await context.add_init_script(stealth_js)

        return context
