document.addEventListener("DOMContentLoaded", () => {
    // --- Theme Toggle ---
    const themeToggleBtn = document.getElementById("theme-toggle");
    const themeIcon = document.getElementById("theme-icon");
    const docRoot = document.documentElement;

    function applyTheme(theme) {
        docRoot.setAttribute("data-theme", theme);
        if (themeIcon) {
            themeIcon.className = theme === "dark" ? "fa-solid fa-moon" : "fa-solid fa-sun";
        }
        localStorage.setItem("theme", theme);
    }

    // Load saved theme or default to dark
    const savedTheme = localStorage.getItem("theme") || "dark";
    applyTheme(savedTheme);

    if (themeToggleBtn) {
        themeToggleBtn.addEventListener("click", () => {
            const currentTheme = docRoot.getAttribute("data-theme");
            const newTheme = currentTheme === "dark" ? "light" : "dark";
            applyTheme(newTheme);
        });
    }

    // --- Navigation ---
    const tabs = document.querySelectorAll(".nav-links li");
    const views = document.querySelectorAll(".view");
    tabs.forEach(tab => {
        tab.addEventListener("click", () => {
            tabs.forEach(t => t.classList.remove("active"));
            views.forEach(v => v.classList.remove("active"));
            tab.classList.add("active");
            document.getElementById(tab.dataset.tab).classList.add("active");
            if (tab.dataset.tab === "queue") fetchQueue();
            if (tab.dataset.tab === "analytics") fetchAnalytics();
            if (tab.dataset.tab === "history") fetchHistory();
        });
    });

    // --- History Management ---
    async function fetchHistory() {
        const history = await api("/api/history");
        const list = document.getElementById("history-list");
        if (!list) return;
        
        if (!history || history.length === 0) {
            list.innerHTML = '<tr><td colspan="3" style="text-align:center; padding:40px; color:var(--text-secondary);">No history found for this workspace.</td></tr>';
            return;
        }

        list.innerHTML = history.map(item => `
            <tr style="border-bottom: 1px solid var(--border-subtle);">
                <td style="padding: 12px; max-width: 400px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                    <a href="${item.url}" target="_blank" style="color: var(--text-primary); text-decoration: none;">${item.title}</a>
                </td>
                <td style="padding: 12px; color: var(--text-secondary);">${new Date(item.date).toLocaleString()}</td>
                <td style="padding: 12px; text-align: right;">
                    <i class="fa-solid fa-check" style="color: var(--md-sys-color-success);"></i>
                </td>
            </tr>
        `).join("");
    }

    document.getElementById("clear-history-btn").onclick = async () => {
        if (!confirm("Clear scraping history for this workspace? This will allow the bot to scrape the same articles again.")) return;
        const res = await api("/api/history/clear", "POST");
        if (res) {
            showToast("History cleared.");
            fetchHistory();
        }
    };

    // --- AI Health Check ---
    document.getElementById("test-ai-btn").onclick = async () => {
        const btn = document.getElementById("test-ai-btn");
        const original = btn.innerHTML;
        btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Testing...';
        btn.disabled = true;
        
        try {
            const res = await fetch("/api/ai/test", {
                method: "POST",
                headers: { "Content-Type": "application/json", "X-Instance": getActiveInstance() }
            });
            const data = await res.json();
            if (res.ok) showToast(data.message, "success");
            else showToast(data.message || "AI Test Failed", "danger");
        } catch(e) {
            showToast("Network Error: Could not test AI", "danger");
        } finally {
            btn.innerHTML = original;
            btn.disabled = false;
        }
    };

    // --- Manual Cycle Trigger ---
    document.getElementById("manual-run-btn").onclick = async () => {
        showToast("Starting manual cycle...", "info");
        const res = await api("/api/bot/manual-run", "POST");
        if (res) showToast(res.message);
    };

    // --- Activity Monitor ---
    async function checkActivity() {
        try {
            const res = await fetch("/api/bot/activity");
            if (res.ok) {
                const data = await res.json();
                const monitor = document.getElementById("activity-monitor");
                const list = document.getElementById("active-instances-list");
                
                if (data.active_instances && data.active_instances.length > 0) {
                    monitor.style.display = "block";
                    list.innerText = data.active_instances.join(", ");
                } else {
                    monitor.style.display = "none";
                }
            }
        } catch(e) {}
    }

    setInterval(checkActivity, 3000);

    let currentSettings = {};

    // --- Instance Management ---
    function getActiveInstance() {
        const selector = document.getElementById("instance-selector");
        return selector ? selector.value : "";
    }

    async function loadInstances() {
        const res = await fetch("/api/instances");
        if (res.ok) {
            const instances = await res.json();
            const selector = document.getElementById("instance-selector");
            if (!selector) return;
            
            // Keep default option
            selector.innerHTML = '<option value="">Default Instance</option>';
            instances.forEach(inst => {
                const opt = document.createElement("option");
                opt.value = inst;
                opt.innerText = inst;
                selector.appendChild(opt);
            });
        }
    }

    document.getElementById("instance-selector").addEventListener("change", () => {
        const active = getActiveInstance();
        const activeInst = active || "Default";
        
        // Update UI labels
        const qName = document.getElementById("queue-instance-name");
        if(qName) qName.innerText = activeInst;
        
        const sName = document.getElementById("settings-instance-name");
        if(sName) sName.innerText = activeInst;

        // Show/Hide sidebar delete button
        const sidebarDelBtn = document.getElementById("sidebar-delete-workspace-btn");
        if (sidebarDelBtn) {
            sidebarDelBtn.style.display = active ? "block" : "none";
        }

        loadSettings();
        fetchQueue();
        fetchQueueStats();
        if (document.getElementById("analytics").classList.contains("active")) fetchAnalytics();
        if (document.getElementById("logs").classList.contains("active")) fetchLogs();
        showToast("Switched to workspace: " + activeInst);
    });

    const handleDeleteWorkspace = async () => {
        const active = getActiveInstance();
        if (!active) {
            showToast("Cannot delete the Default Workspace.", "info");
            return;
        }

        if (!confirm(`Are you absolutely sure? This will PERMANENTLY DELETE all data for '${active}'. This cannot be undone.`)) {
            return;
        }

        const res = await fetch("/api/instances/delete", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: active })
        });

        if (res.ok) {
            showToast(`Workspace '${active}' deleted successfully.`);
            
            // Optimistically remove from dropdown
            const selector = document.getElementById("instance-selector");
            const toRemove = Array.from(selector.options).find(opt => opt.value === active);
            if (toRemove) toRemove.remove();
            
            // Switch back to default
            selector.value = "";
            selector.dispatchEvent(new Event('change'));
            
            // Reload from backend after a delay to ensure batch script finished
            setTimeout(() => {
                loadInstances();
            }, 3000);
        } else {
            const err = await res.json();
            showToast(err.error || "Failed to delete workspace", "danger");
        }
    };

    document.getElementById("sidebar-delete-workspace-btn").onclick = handleDeleteWorkspace;
    document.getElementById("delete-workspace-btn").onclick = handleDeleteWorkspace;

    document.getElementById("open-browser-btn").onclick = async () => {
        const active = getActiveInstance();
        showToast(`Opening session browser for ${active || 'Default'}...`, "info");
        
        const res = await fetch("/api/instances/browser", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name: active })
        });
        
        if (!res.ok) {
            const err = await res.json();
            showToast(err.error || "Failed to open browser", "danger");
        }
    };

    // --- Core API ---
    async function api(url, method = "GET", body = null) {
        try {
            const headers = { 
                "Content-Type": "application/json",
                "X-Instance": getActiveInstance()
            };
            const opt = { method, headers };
            if (body) opt.body = JSON.stringify(body);
            const res = await fetch(url, opt);
            return res.ok ? await res.json() : null;
        } catch (e) { return null; }
    }

    // --- Pipeline Stats ---
    async function fetchQueueStats() {
        const stats = await api("/api/queue/stats");
        if (stats) {
            const elScraped = document.getElementById("stat-scraped");
            const elRewritten = document.getElementById("stat-rewritten");
            const elReady = document.getElementById("stat-ready");
            const elFailed = document.getElementById("stat-failed");
            
            if (elScraped) elScraped.innerText = stats.scraped || 0;
            if (elRewritten) elRewritten.innerText = stats.rewritten || 0;
            if (elReady) elReady.innerText = stats.ready || 0;
            if (elFailed) elFailed.innerText = stats.failed || 0;
        }
    }

    // Helper to gather all settings from UI
    function gatherAllSettings() {
        const topics = [];
        document.querySelectorAll(".topic-row").forEach(row => {
            const nameEl = row.querySelector(".t-name");
            const wpEl = row.querySelector(".t-wp");
            const gtEl = row.querySelector(".t-gt");
            const rssEl = row.querySelector(".t-rss");
            
            if (nameEl) {
                topics.push({
                    name: nameEl.value,
                    wp_category_id: wpEl ? wpEl.value : "1", // Send as string, backend will handle ID vs Name
                    google_topic: gtEl ? gtEl.value : "WORLD",
                    rss_url: rssEl ? rssEl.value : ""
                });
            }
        });

        const getVal = (id, def = "") => {
            const el = document.getElementById(id);
            return el ? el.value : def;
        };

        const getNum = (id, def = 0) => {
            const el = document.getElementById(id);
            return el ? parseInt(el.value) || def : def;
        };

        const getFloat = (id, def = 0.0) => {
            const el = document.getElementById(id);
            return el ? parseFloat(el.value) || def : def;
        };

        const getCheck = (id, def = false) => {
            const el = document.getElementById(id);
            return el ? el.checked : def;
        };

        return {
            scraper_settings: {
                hl: getVal("scraper_lang", "en-US"),
                gl: getVal("scraper_region", "US"),
                ceid: getVal("scraper_ceid", "US:en")
            },
            proxy: {
                server: getVal("proxy_server"),
                username: getVal("proxy_username"),
                password: getVal("proxy_password")
            },
            wordpress: {
                url: getVal("wp_url"),
                username: getVal("wp_username"),
                app_password: getVal("wp_app_password")
            },
            ai: { tool: getVal("ai_tool", "chatgpt") },
            advanced: {
                similarity_threshold: getFloat("similarity_threshold", 0.7),
                min_article_len: getNum("min_article_len", 500),
                image_crop_pct: getNum("image_crop_pct", 5)
            },
            bot: {
                run_interval_hours: getNum("run_interval_hours", 1),
                run_interval_minutes: getNum("run_interval_minutes", 0),
                auto_publish: getCheck("auto_publish", true)
            },
            topics: topics,
            prompts: {
                article: getVal("prompt_article"),
                title: getVal("prompt_title"),
                seo: getVal("prompt_seo"),
                fact_check: getVal("prompt_fact_check"),
                flux: getVal("prompt_flux")
            }
        };
    }

    // --- Load Settings ---
    async function loadSettings() {
        const s = await api("/api/settings");
        if (!s) return;
        currentSettings = s;

        if (s.scraper_settings) {
            if(document.getElementById("scraper_lang")) document.getElementById("scraper_lang").value = s.scraper_settings.hl || "en-US";
            if(document.getElementById("scraper_region")) document.getElementById("scraper_region").value = s.scraper_settings.gl || "US";
            if(document.getElementById("scraper_ceid")) document.getElementById("scraper_ceid").value = s.scraper_settings.ceid || "US:en";
        }

        if (s.proxy) {
            if(document.getElementById("proxy_server")) document.getElementById("proxy_server").value = s.proxy.server || "";
            if(document.getElementById("proxy_username")) document.getElementById("proxy_username").value = s.proxy.username || "";
            if(document.getElementById("proxy_password")) document.getElementById("proxy_password").value = s.proxy.password || "";
        }

        if (s.wordpress) {
            document.getElementById("wp_url").value = s.wordpress.url || "";
            document.getElementById("wp_username").value = s.wordpress.username || "";
            document.getElementById("wp_app_password").value = s.wordpress.app_password || "";
        }
        if (s.ai) {
            document.getElementById("ai_tool").value = s.ai.tool || "chatgpt";
        }
        if (s.advanced) {
            document.getElementById("similarity_threshold").value = s.advanced.similarity_threshold || 0.7;
            document.getElementById("min_article_len").value = s.advanced.min_article_len || 600;
            const cropInput = document.getElementById("image_crop_pct");
            if(cropInput) cropInput.value = s.advanced.image_crop_pct || 5;
        }
        if (s.bot) {
            document.getElementById("run_interval_hours").value = s.bot.run_interval_hours || 0;
            document.getElementById("run_interval_minutes").value = s.bot.run_interval_minutes || 0;
            document.getElementById("auto_publish").checked = s.bot.auto_publish !== false;
        }
        if (s.prompts) {
            if(document.getElementById("prompt_article")) document.getElementById("prompt_article").value = s.prompts.article || "";
            if(document.getElementById("prompt_title")) document.getElementById("prompt_title").value = s.prompts.title || "";
            if(document.getElementById("prompt_seo")) document.getElementById("prompt_seo").value = s.prompts.seo || "";
            if(document.getElementById("prompt_fact_check")) document.getElementById("prompt_fact_check").value = s.prompts.fact_check || "";
            if(document.getElementById("prompt_flux")) document.getElementById("prompt_flux").value = s.prompts.flux || "";
        }
        renderTopics(s.topics || []);
    }

    // --- AI Prompts Saving ---
    document.getElementById("save-prompts-btn").onclick = async () => {
        const settings = gatherAllSettings();
        const res = await api("/api/settings", "POST", settings);
        if (res) {
            showToast("AI Prompts saved!");
            currentSettings = settings;
        }
    };

    // --- Topics ---
    function renderTopics(topics) {
        const list = document.getElementById("topics-list");
        list.innerHTML = "";
        if (topics.length === 0) {
            list.innerHTML = "<p class='empty-state' style='padding:20px; color:var(--text-secondary); text-align:center;'>No data sources configured.</p>";
        } else {
            topics.forEach(t => addTopicRow(t));
        }
    }

    function addTopicRow(data = {}) {
        const list = document.getElementById("topics-list");
        const empty = list.querySelector(".empty-state");
        if (empty) empty.remove();

        const div = document.createElement("div");
        div.className = "topic-row";
        
        const gtValue = data.google_topic || 'WORLD';
        
        div.innerHTML = `
            <div class="form-group" style="margin:0;">
                <label>Topic Name</label>
                <input type="text" class="t-name" value="${data.name || ''}" placeholder="Technology">
            </div>
            <div class="form-group" style="margin:0;">
                <label>WP Category (ID or Name)</label>
                <input type="text" class="t-wp" value="${data.wp_category_id || ''}" placeholder="e.g. 5 or Tech">
            </div>
            <div class="form-group" style="margin:0;">
                <label>Google News Tag</label>
                <div class="select-wrapper">
                    <select class="t-gt">
                        <option value="NATION" ${gtValue === 'NATION' ? 'selected' : ''}>Nation</option>
                        <option value="WORLD" ${gtValue === 'WORLD' ? 'selected' : ''}>World</option>
                        <option value="POLITICS" ${gtValue === 'POLITICS' ? 'selected' : ''}>Politics</option>
                        <option value="BUSINESS" ${gtValue === 'BUSINESS' ? 'selected' : ''}>Business</option>
                        <option value="TECHNOLOGY" ${gtValue === 'TECHNOLOGY' ? 'selected' : ''}>Tech</option>
                        <option value="SCIENCE" ${gtValue === 'SCIENCE' ? 'selected' : ''}>Science</option>
                        <option value="HEALTH" ${gtValue === 'HEALTH' ? 'selected' : ''}>Health</option>
                        <option value="SPORTS" ${gtValue === 'SPORTS' ? 'selected' : ''}>Sports</option>
                        <option value="ENTERTAINMENT" ${gtValue === 'ENTERTAINMENT' ? 'selected' : ''}>Ent.</option>
                    </select>
                    <i class="fa-solid fa-chevron-down select-arrow"></i>
                </div>
            </div>
            <div class="form-group" style="margin:0;">
                <label>Custom RSS (Optional)</label>
                <input type="url" class="t-rss" value="${data.rss_url || ''}" placeholder="https://...">
            </div>
            <button class="btn btn-outline" style="color:var(--status-danger); border-color:var(--border-strong);" onclick="this.parentElement.remove()">
                <i class="fa-solid fa-xmark"></i>
            </button>
        `;
        list.appendChild(div);
    }

    document.getElementById("add-topic-btn").onclick = () => addTopicRow();

    document.getElementById("save-topics-btn").onclick = async () => {
        const updatedSettings = gatherAllSettings();
        const res = await api("/api/settings", "POST", updatedSettings);
        if (res) showToast("Data sources saved!");
    };

    // --- Settings Submit ---
    document.getElementById("settings-form").onsubmit = async (e) => {
        e.preventDefault();
        const updatedSettings = gatherAllSettings();
        const res = await api("/api/settings", "POST", updatedSettings);
        if (res) {
            showToast("Settings saved successfully!");
            loadSettings();
        }
    };

    // --- Bot Control ---
    async function checkStatus() {
        const s = await api("/api/bot/status");
        const isRunning = s && s.running;
        const btnH = document.getElementById("toggle-bot-btn");
        const btnM = document.getElementById("toggle-bot-btn-main");
        const dot = document.getElementById("status-dot");
        const txt = document.getElementById("status-text");

        if(!btnH || !btnM) return;

        btnH.className = isRunning ? "btn btn-danger btn-sm" : "btn btn-primary btn-sm";
        btnH.innerText = isRunning ? "Stop Orchestrator" : "Start Orchestrator";
        btnM.className = isRunning ? "btn btn-danger" : "btn btn-primary";
        btnM.innerText = isRunning ? "Stop System" : "Start System";
        dot.className = isRunning ? "pulse-dot running" : "pulse-dot stopped";
        txt.innerText = isRunning ? "Orchestrator Online" : "Orchestrator Offline";
    }

    const toggleBot = async () => {
        showToast("Changing orchestrator state...", "info");
        await api("/api/bot/toggle", "POST");
        setTimeout(checkStatus, 1500);
    };
    document.getElementById("toggle-bot-btn").onclick = toggleBot;
    document.getElementById("toggle-bot-btn-main").onclick = toggleBot;

    // --- Queue ---
    async function fetchQueue() {
        const data = await api("/api/queue");
        const list = document.getElementById("queue-list");
        if (!data || data.length === 0) {
            list.innerHTML = `<div style="text-align:center; padding:50px; color:var(--md-sys-color-on-surface-variant); border: 1px dashed var(--md-sys-color-outline-variant); border-radius: 8px;">Review Queue is currently empty.</div>`;
            return;
        }
        
        list.innerHTML = "";
        data.reverse().forEach(item => {
            if (!item.title) return;
            const div = document.createElement("div");
            
            const isPublished = item.status === "published";
            const isFailed = item.status && item.status.startsWith("failed_");
            const isProcessing = item.status === "scraped" || item.status === "rewritten";
            
            let statusClass = 'ready';
            if (isPublished) statusClass = 'published';
            if (isFailed) statusClass = 'failed';
            if (isProcessing) statusClass = 'processing';

            div.className = `queue-item ${statusClass}`;
            
            let badgeHtml = '';
            if (isPublished) {
                badgeHtml = `<span class="badge badge-success"><i class="fa-solid fa-check"></i> Published</span>`;
            } else if (isFailed) {
                const failReason = item.status === "failed_rewrite" ? "AI Rewrite Failed" : "Image Gen Failed";
                badgeHtml = `<span class="badge badge-danger"><i class="fa-solid fa-triangle-exclamation"></i> ${failReason}</span>`;
            } else if (isProcessing) {
                const step = item.status === "scraped" ? "Awaiting AI" : "Awaiting Media";
                badgeHtml = `<span class="badge badge-warning"><i class="fa-solid fa-gear fa-spin"></i> ${step}</span>`;
            } else {
                badgeHtml = `<span class="badge badge-info">Ready</span>`;
            }

            let actionButtons = '';
            if (isPublished) {
                actionButtons = `<a href="${item.published_url}" target="_blank" class="btn btn-outline btn-sm action-btn">View Post</a>`;
            } else if (isFailed || isProcessing) {
                actionButtons = `
                <button class="btn btn-outline btn-sm action-btn" onclick="window.retryItem(event, '${item.id}', '${item.status === 'failed_image' ? 'rewritten' : 'scraped'}')">
                    <i class="fa-solid fa-rotate-right"></i> Retry
                </button>`;
            } else {
                actionButtons = `
                <button class="btn btn-outline btn-sm action-btn" onclick="window.editItem(event, '${item.id}')">Edit</button>
                <button class="btn btn-primary btn-sm action-btn" onclick="window.publishItem(event, '${item.id}')">Publish</button>`;
            }

            const imageTag = item.image_url ? `<img src="${item.image_url}" class="queue-item-image" alt="Thumbnail">` : `<div class="queue-item-image" style="display:flex; align-items:center; justify-content:center; color:var(--md-sys-color-outline);"><i class="fa-solid fa-image fa-2x"></i></div>`;

            div.innerHTML = `
                <div class="queue-item-header">
                    <div class="queue-item-checkbox">
                        <input type="checkbox" class="queue-checkbox" value="${item.id}">
                    </div>
                    <div class="queue-item-info">
                        <h4>${item.title}</h4>
                        <p>${item.topic_name} • WP Cat: <strong>${item.category_id || '1'}</strong> • ID: ${item.id.slice(-6)}</p>
                    </div>
                    <div>
                        ${badgeHtml}
                    </div>
                    <div style="color:var(--md-sys-color-on-surface-variant); font-size:0.75rem; text-align:right;">
                        ${isReadyAndNotPublished(item) ? `Next in: <b class="countdown-timer" data-time="${item.scheduled_at}" style="color:var(--md-sys-color-primary);">--:--:--</b>` : ''}
                    </div>
                    <i class="fa-solid fa-chevron-down queue-item-chevron"></i>
                </div>
                <div class="queue-item-body">
                    <div class="queue-item-content">
                        ${imageTag}
                        <div class="queue-item-text">
                            ${item.body.replace(/\n/g, '<br>')}
                            <hr style="border:0; border-top:1px solid var(--md-sys-color-outline-variant); margin:16px 0;">
                            <strong>SEO Description:</strong> ${item.seo_desc || "None"}
                        </div>
                    </div>
                    <div class="queue-item-actions">
                        ${actionButtons}
                    </div>
                </div>
            `;
            
            // Add click listener to toggle accordion (ignoring clicks on the checkbox and buttons)
            const header = div.querySelector('.queue-item-header');
            header.addEventListener('click', (e) => {
                if (e.target.tagName.toLowerCase() !== 'input' && !e.target.closest('.action-btn')) {
                    div.classList.toggle('expanded');
                }
            });
            
            list.appendChild(div);
        });
        
        const selectAllCb = document.getElementById("select-all-queue");
        if(selectAllCb) selectAllCb.checked = false;
    }

    function isReadyAndNotPublished(item) {
        return item.status === 'ready' && item.scheduled_at;
    }

    // --- Bulk Actions Logic ---
    document.getElementById("select-all-queue")?.addEventListener("change", (e) => {
        const checkboxes = document.querySelectorAll(".queue-checkbox");
        checkboxes.forEach(cb => cb.checked = e.target.checked);
    });

    document.getElementById("delete-selected-btn")?.addEventListener("click", async () => {
        const checked = Array.from(document.querySelectorAll(".queue-checkbox:checked")).map(cb => cb.value);
        if (checked.length === 0) {
            showToast("Select at least one article.", "info");
            return;
        }
        if (!confirm(`Delete ${checked.length} selected articles?`)) return;
        
        showToast("Deleting...", "info");
        const res = await api("/api/queue/delete", "POST", { id: checked });
        if (res) { showToast(`Deleted ${checked.length} items.`); fetchQueue(); fetchQueueStats(); }
    });

    document.getElementById("clear-all-btn")?.addEventListener("click", async () => {
        if (!confirm("WARNING: Delete ALL articles in this workspace?")) return;
        const res = await api("/api/queue/clear", "POST");
        if (res) { showToast("Queue cleared."); fetchQueue(); fetchQueueStats(); }
    });

    window.retryItem = async (e, id, previousStatus) => {
        if(e) e.stopPropagation();
        showToast("Retrying...", "info");
        const res = await fetch("/api/queue/retry", {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-Instance": getActiveInstance() },
            body: JSON.stringify({ id: id, status: previousStatus })
        });
        if (res.ok) { fetchQueue(); fetchQueueStats(); }
    };

    window.editItem = async (e, id) => {
        if(e) e.stopPropagation();
        const queue = await api("/api/queue");
        const item = queue.find(a => a.id === id);
        if (!item) return;

        document.getElementById("edit-article-id").value = id;
        document.getElementById("edit-title").value = item.title;
        document.getElementById("edit-body").value = item.body;
        document.getElementById("edit-seo").value = item.seo_desc || "";
        
        document.getElementById('edit-modal').style.display = 'block';
    };

    window.saveEdit = async () => {
        const id = document.getElementById("edit-article-id").value;
        const data = {
            id: id,
            title: document.getElementById("edit-title").value,
            body: document.getElementById("edit-body").value,
            seo_desc: document.getElementById("edit-seo").value
        };
        const res = await api("/api/queue/update", "POST", data);
        if (res) {
            showToast("Saved!");
            document.getElementById('edit-modal').style.display = 'none';
            fetchQueue();
        }
    };

    window.publishItem = async (e, id) => {
        if(e) e.stopPropagation();
        showToast("Publishing...", "info");
        const res = await api("/api/queue/publish", "POST", { id });
        if (res) {
            fetchQueue();
            fetchQueueStats();
        }
    };

    window.deleteItem = async (id) => {
        await api("/api/queue/delete", "POST", { id: [id] });
        fetchQueue();
        fetchQueueStats();
    };

    // --- Logs ---
    async function fetchLogs() {
        const source = document.getElementById("log-source-selector").value;
        const label = document.getElementById("terminal-source-label");
        
        let url = "/api/logs";
        if (source === "system") {
            url = "/api/logs?instance=__system__"; // Special flag for app.py
            label.innerText = "master.log (Orchestrator)";
        } else {
            label.innerText = "bot.log (Workspace)";
        }

        const res = await api(url);
        const out = document.getElementById("log-output");
        if (res && out) {
            out.innerText = res.logs || "No logs yet...";
            out.scrollTop = out.scrollHeight;
        }
    }

    document.getElementById("log-source-selector").onchange = fetchLogs;

    function showToast(msg, type = "success") {
        const c = document.getElementById("toast-container");
        if(!c) return;
        const t = document.createElement("div");
        t.className = `toast toast-${type} show`;
        t.innerText = msg;
        c.appendChild(t);
        setTimeout(() => t.remove(), 3000);
    }

    // --- Real-time Countdown Timer ---
    function updateTimers() {
        const timers = document.querySelectorAll(".countdown-timer");
        const now = new Date().getTime();

        timers.forEach(el => {
            const target = parseInt(el.dataset.time);
            if (!target) return;
            const diff = target - now;

            if (diff <= 0) {
                el.innerText = "Due Now";
                el.style.color = "var(--md-sys-color-success)";
                return;
            }

            const h = Math.floor(diff / (1000 * 60 * 60));
            const m = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
            const s = Math.floor((diff % (1000 * 60)) / 1000);

            const hh = h.toString().padStart(2, '0');
            const mm = m.toString().padStart(2, '0');
            const ss = s.toString().padStart(2, '0');

            el.innerText = `${hh}:${mm}:${ss}`;
        });
    }

    setInterval(updateTimers, 1000);

    // --- WordPress Logic ---
    document.getElementById("test-wp-btn").onclick = async () => {
        const btn = document.getElementById("test-wp-btn");
        const originalText = btn.innerText;
        btn.innerText = "Verifying...";
        btn.disabled = true;
        
        // Gather current UI values to test before saving
        const testData = {
            url: document.getElementById("wp_url").value,
            username: document.getElementById("wp_username").value,
            password: document.getElementById("wp_app_password").value
        };

        try {
            const res = await fetch("/api/wordpress/test", {
                method: "POST",
                headers: { 
                    "Content-Type": "application/json",
                    "X-Instance": getActiveInstance()
                },
                body: JSON.stringify(testData)
            });
            
            const result = await res.json();
            
            if (res.ok && result.status === "success") {
                showToast(result.message, "success");
            } else {
                showToast(result.message || "Connection failed", "danger");
            }
        } catch (e) {
            showToast("Network error: Could not reach the bot server.", "danger");
        } finally {
            btn.innerText = originalText;
            btn.disabled = false;
        }
    };

    document.getElementById("bulk-publish-btn")?.addEventListener("click", async () => {
        const checked = Array.from(document.querySelectorAll(".queue-checkbox:checked")).map(cb => cb.value);
        if (checked.length === 0) {
            showToast("Select articles to publish.", "info");
            return;
        }
        
        if (!confirm(`Publish ${checked.length} selected articles to WordPress?`)) return;
        
        const btn = document.getElementById("bulk-publish-btn");
        btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Publishing...';
        btn.disabled = true;
        
        showToast(`Started bulk publishing of ${checked.length} items...`, "info");
        
        const res = await api("/api/queue/bulk-publish", "POST", { ids: checked });
        if (res) {
            showToast(`Bulk Publish Complete: ${res.success} succeeded, ${res.failed} failed.`);
            fetchQueue();
            fetchQueueStats();
        }
        
        btn.innerHTML = '<i class="fa-solid fa-upload"></i> Publish Selected';
        btn.disabled = false;
    });

    // Initialize
    loadInstances().then(() => {
        loadSettings();
        fetchQueueStats();
    });
    checkStatus();
    setInterval(checkStatus, 5000);
    setInterval(() => { 
        if(document.getElementById("dashboard").classList.contains("active")) fetchQueueStats();
        if(document.getElementById("logs").classList.contains("active")) fetchLogs(); 
        if(document.getElementById("queue").classList.contains("active")) fetchQueue();
    }, 10000);
});