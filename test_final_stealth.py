import asyncio
from playwright.async_api import async_playwright
from core_engine.browser_factory import BrowserFactory
import json

async def run_audit(workspace_name):
    factory = BrowserFactory(workspace_name)
    
    async with async_playwright() as p:
        # Ստեղծում ենք մեր «անտեսանելի» կոնտեքստը
        context = await factory.create_stealth_context(p, headless=True)
        page = await context.new_page()
        
        print(f"\n--- STEALTH AUDIT FOR: {workspace_name} ---")
        
        # Գնում ենք դեպի ստուգող էջ (կարող ենք նաև լոկալ ստուգել)
        await page.goto("https://bot.sannysoft.com/")
        await page.wait_for_timeout(2000) # Սպասում ենք թեստերի ավարտին

        # Կատարում ենք մեր սեփական խորքային ստուգումները
        audit_results = await page.evaluate("""
            () => {
                const results = {};
                
                // 1. Ստուգել window.chrome
                results.chrome_exists = !!window.chrome;
                results.chrome_runtime = window.chrome && !!window.chrome.runtime;
                results.chrome_app = window.chrome && !!window.chrome.app;
                
                // 2. Ստուգել navigator.webdriver
                results.webdriver = navigator.webdriver;
                
                // 3. Փնտրել CDC հետքեր
                results.cdc_traces = Object.keys(window).filter(k => k.match(/cdc_[a-zA-Z0-9]/ig));
                
                // 4. Ստուգել Plugins տիպը
                results.plugins_is_native = navigator.plugins instanceof PluginArray;
                results.plugins_count = navigator.plugins.length;
                
                // 5. Ստուգել WebGL
                const canvas = document.createElement('canvas');
                const gl = canvas.getContext('webgl');
                const debugInfo = gl.getExtension('WEBGL_debug_renderer_info');
                results.webgl_vendor = gl.getParameter(debugInfo.UNMASKED_VENDOR_WEBGL);
                results.webgl_renderer = gl.getParameter(debugInfo.UNMASKED_RENDERER_WEBGL);
                
                return results;
            }
        """)

        print(json.dumps(audit_results, indent=2))
        
        # Ստուգում ենք Intoli թեստերի արդյունքը էջի վրա
        failed_tests = await page.locator(".failed").count()
        if failed_tests == 0:
            print("\n[✅] ALL BASIC STEALTH TESTS PASSED ON SANNYSOFT!")
        else:
            print(f"\n[⚠️] {failed_tests} TESTS FAILED ON SANNYSOFT.")

        await context.close()

if __name__ == "__main__":
    asyncio.run(run_audit("AdvancedSite_02"))
