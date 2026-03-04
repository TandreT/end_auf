document.addEventListener("DOMContentLoaded", () => {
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
        });
    });

    let currentSettings = {};

    // --- Core API ---
    async function api(url, method = "GET", body = null) {
        try {
            const opt = { method, headers: { "Content-Type": "application/json" } };
            if (body) opt.body = JSON.stringify(body);
            const res = await fetch(url, opt);
            return res.ok ? await res.json() : null;
        } catch (e) { return null; }
    }

    // Helper to gather all settings from UI
    function gatherAllSettings() {
        const topics = [];
        document.querySelectorAll(".topic-item").forEach(row => {
            topics.push({
                name: row.querySelector(".t-name").value,
                wp_category_id: parseInt(row.querySelector(".t-wp").value) || 1,
                google_topic: row.querySelector(".t-gt").value,
                rss_url: row.querySelector(".t-rss").value
            });
        });

        return {
            wordpress: {
                url: document.getElementById("wp_url").value,
                username: document.getElementById("wp_username").value,
                app_password: document.getElementById("wp_app_password").value
            },
            ai: { 
                tool: document.getElementById("ai_tool").value,
                gemini_api_key: document.getElementById("gemini_api_key") ? document.getElementById("gemini_api_key").value : "",
                hf_token: document.getElementById("hf_token") ? document.getElementById("hf_token").value : ""
            },
            advanced: {
                similarity_threshold: parseFloat(document.getElementById("similarity_threshold").value),
                min_article_len: parseInt(document.getElementById("min_article_len").value),
                image_crop_pct: parseInt(document.getElementById("image_crop_pct").value) || 5
            },
            bot: {
                run_interval_hours: parseInt(document.getElementById("run_interval_hours").value) || 0,
                run_interval_minutes: parseInt(document.getElementById("run_interval_minutes").value) || 0,
                auto_publish: document.getElementById("auto_publish").checked
            },
            topics: topics,
            prompts: {
                article: document.getElementById("prompt_article") ? document.getElementById("prompt_article").value : "",
                title: document.getElementById("prompt_title") ? document.getElementById("prompt_title").value : "",
                seo: document.getElementById("prompt_seo") ? document.getElementById("prompt_seo").value : "",
                fact_check: document.getElementById("prompt_fact_check") ? document.getElementById("prompt_fact_check").value : ""
            }
        };
    }

    // --- Load Settings ---
    async function loadSettings() {
        const s = await api("/api/settings");
        if (!s) return;
        currentSettings = s;

        if (s.wordpress) {
            document.getElementById("wp_url").value = s.wordpress.url || "";
            document.getElementById("wp_username").value = s.wordpress.username || "";
            document.getElementById("wp_app_password").value = s.wordpress.app_password || "";
            const dashWp = document.getElementById("dash-wp-url");
            if(dashWp) dashWp.innerText = s.wordpress.url || "Not Set";
        }
        if (s.ai) {
            document.getElementById("ai_tool").value = s.ai.tool || "chatgpt";
            if (document.getElementById("gemini_api_key")) document.getElementById("gemini_api_key").value = s.ai.gemini_api_key || "";
            if (document.getElementById("hf_token")) document.getElementById("hf_token").value = s.ai.hf_token || "";
            const dashAi = document.getElementById("dash-ai-tool");
            if(dashAi) dashAi.innerText = s.ai.tool.toUpperCase();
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
        }
        renderTopics(s.topics || []);
    }

    // --- AI Prompts Saving ---
    document.getElementById("save-prompts-btn").onclick = async () => {
        const settings = gatherAllSettings();
        const res = await api("/api/settings", "POST", settings);
        if (res) {
            showToast("AI Prompts updated successfully!");
            currentSettings = settings;
        }
    };

    // --- Topics ---
    function renderTopics(topics) {
        const list = document.getElementById("topics-list");
        list.innerHTML = "";
        if (topics.length === 0) {
            list.innerHTML = "<p class='empty-state' style='padding:20px; color:#666;'>No topics configured.</p>";
        } else {
            topics.forEach(t => addTopicRow(t));
        }
    }

    function addTopicRow(data = {}) {
        const list = document.getElementById("topics-list");
        // Remove empty state if present
        const empty = list.querySelector(".empty-state");
        if (empty) empty.remove();

        const div = document.createElement("div");
        div.className = "topic-item visible";
        div.style = "display: grid; grid-template-columns: 1fr 0.5fr 1fr 1.5fr auto; gap: 15px; background: rgba(255,255,255,0.03); padding: 15px; border-radius: 12px; margin-bottom: 12px; align-items: end; border: 1px solid rgba(255,255,255,0.05);";
        
        div.innerHTML = `
            <div class="topic-field">
                <label style="display:block; font-size:0.7rem; color:#888; margin-bottom:5px; text-transform:uppercase;">Topic Name</label>
                <input type="text" class="t-name" value="${data.name || ''}" placeholder="e.g. Technology" style="width:100%">
            </div>
            <div class="topic-field">
                <label style="display:block; font-size:0.7rem; color:#888; margin-bottom:5px; text-transform:uppercase;">WP ID</label>
                <input type="number" class="t-wp" value="${data.wp_category_id || ''}" placeholder="1" style="width:100%">
            </div>
            <div class="topic-field">
                <label style="display:block; font-size:0.7rem; color:#888; margin-bottom:5px; text-transform:uppercase;">Google News Tag</label>
                <input type="text" class="t-gt" value="${data.google_topic || ''}" placeholder="WORLD" style="width:100%">
            </div>
            <div class="topic-field">
                <label style="display:block; font-size:0.7rem; color:#888; margin-bottom:5px; text-transform:uppercase;">Custom RSS URL</label>
                <input type="url" class="t-rss" value="${data.rss_url || ''}" placeholder="https://..." style="width:100%">
            </div>
            <button class="remove-topic-btn" style="margin-bottom:10px; background:none; border:none; color:#ff4444; cursor:pointer; font-size:1.1rem;" onclick="this.parentElement.remove()">
                <i class="fa-solid fa-trash"></i>
            </button>
        `;
        list.appendChild(div);
    }

    document.getElementById("add-topic-btn").onclick = () => addTopicRow();

    document.getElementById("save-topics-btn").onclick = async () => {
        const updatedSettings = gatherAllSettings();
        const res = await api("/api/settings", "POST", updatedSettings);
        if (res) showToast("Topics and settings saved!");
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
        const dtxt = document.getElementById("dash-status");

        if(!btnH || !btnM) return;

        btnH.className = isRunning ? "btn btn-danger btn-sm" : "btn btn-primary btn-sm";
        btnH.innerHTML = isRunning ? '<i class="fa-solid fa-stop"></i> Stop Bot' : '<i class="fa-solid fa-play"></i> Start Bot';
        btnM.className = isRunning ? "btn btn-danger" : "btn btn-primary";
        btnM.innerText = isRunning ? "Stop Bot" : "Start Bot";
        dot.className = isRunning ? "pulse-dot running" : "pulse-dot stopped";
        txt.innerText = isRunning ? "Bot is Running" : "Bot is Stopped";
        dtxt.innerText = isRunning ? "Running" : "Stopped";
    }

    const toggleBot = async () => {
        showToast("Changing bot state...", "info");
        await api("/api/bot/toggle", "POST");
        setTimeout(checkStatus, 1500);
    };
    document.getElementById("toggle-bot-btn").onclick = toggleBot;
    document.getElementById("toggle-bot-btn-main").onclick = toggleBot;

    // --- Queue ---
    let _lastQueueDataStr = "";

    async function fetchQueue() {
        const data = await api("/api/queue");
        const list = document.getElementById("queue-list");
        
        if (!data || data.length === 0) {
            const emptyHtml = `<div style="text-align:center; padding:50px; color:#666;"><i class="fa-solid fa-inbox" style="font-size:3rem; margin-bottom:15px; opacity:0.3;"></i><p>Review Queue is currently empty.</p></div>`;
            if (list.innerHTML !== emptyHtml) {
                list.innerHTML = emptyHtml;
                _lastQueueDataStr = "";
            }
            return;
        }
        
        // Smart anti-flicker check: only redraw if data changed
        // We compare the raw data string to detect new items, deletions, or status changes
        const currentDataStr = JSON.stringify(data);
        if (_lastQueueDataStr === currentDataStr) {
            return; // No changes, skip redrawing to prevent flickering!
        }
        _lastQueueDataStr = currentDataStr;
        
        // Save checked state before redrawing
        const checkedIds = Array.from(document.querySelectorAll('.queue-checkbox:checked')).map(cb => cb.value);

        list.innerHTML = "";
        data.reverse().forEach(item => {
            if (!item.title) return;
            const div = document.createElement("div");
            div.className = "glass-panel queue-item";
            const isPublished = item.status === "published";
            
            div.style = `margin-bottom:30px; padding:0; overflow:hidden; display:flex; flex-direction:column; border-radius:15px; border: 1px solid ${isPublished ? 'rgba(16,185,129,0.2)' : 'rgba(255,255,255,0.1)'}; max-height: 850px;`;
            
            const badge = isPublished ? 
                `<span style="background:rgba(16,185,129,0.1); color:#10b981; padding:5px 12px; border-radius:20px; font-size:0.75rem; font-weight:600; text-transform:uppercase; margin-left:10px;"><i class="fa-solid fa-circle-check"></i> Published</span>` :
                `<span style="background:rgba(59,130,246,0.1); color:#3b82f6; padding:5px 12px; border-radius:20px; font-size:0.75rem; font-weight:600; text-transform:uppercase; margin-left:10px;">Pending</span>
                 <span style="color:#888; font-size:0.75rem; margin-left:15px;">
                    <i class="fa-solid fa-clock"></i> Next Post in: 
                    <b class="countdown-timer" data-time="${item.scheduled_at}" style="color:var(--primary); min-width:80px; display:inline-block;">--:--:--</b>
                 </span>`;

            const imageTag = item.image_url ? `<img src="${item.image_url}" class="queue-item-image" alt="Article Image" style="width: 100%; height: 300px; object-fit: cover; border-bottom: 1px solid rgba(255,255,255,0.05); display: block;">` : '';

            const actionButtons = isPublished ?
                `<a href="${item.published_url || '#'}" target="_blank" class="btn btn-success" style="flex:1; text-decoration:none; text-align:center; display:flex; align-items:center; justify-content:center;">
                    <i class="fa-solid fa-arrow-up-right-from-square"></i> &nbsp; View on Website
                </a>` :
                `<a href="${item.source_url}" target="_blank" class="btn btn-outline" style="flex:0.3; text-decoration:none; text-align:center; display:flex; align-items:center; justify-content:center;" title="View Original Source">
                    <i class="fa-solid fa-link"></i>
                </a>
                <button class="btn btn-outline" style="flex:0.7;" onclick="window.editItem('${item.id}')">
                    <i class="fa-solid fa-pen-to-square"></i> Edit
                </button>
                <button class="btn btn-success" style="flex:1;" onclick="window.publishItem('${item.id}')">
                    <i class="fa-solid fa-check"></i> Approve & Publish
                </button>`;

            const isChecked = checkedIds.includes(item.id.toString()) ? 'checked' : '';

            div.innerHTML = `
                ${imageTag}
                <div style="padding:25px; display:flex; flex-direction:column; overflow:hidden;">
                    <div style="display:flex; justify-content:space-between; align-items:start; margin-bottom:20px;">
                        <div style="display:flex; gap:18px; align-items:flex-start; width: 100%;">
                            <div style="padding-top: 6px;">
                                <input type="checkbox" class="queue-checkbox" value="${item.id}" ${isChecked} style="transform:scale(1.4); cursor:pointer; accent-color: var(--primary);" onchange="window.updateSelection()">
                            </div>
                            <div style="flex: 1;">
                                <h2 id="title-${item.id}" style="margin:0; font-size:1.4rem; color:#fff; line-height:1.3; font-weight: 600;">${item.title}</h2>
                                <div style="margin-top:12px; display:flex; align-items:center; gap: 12px; flex-wrap: wrap;">
                                    <span style="color:#888; font-size:0.75rem; font-weight:600; text-transform:uppercase; letter-spacing: 1px;">
                                        <i class="fa-solid fa-tag" style="margin-right: 4px; opacity: 0.7;"></i> ${item.topic_name}
                                    </span>
                                    ${badge}
                                </div>
                            </div>
                        </div>
                        <button class="btn btn-outline btn-sm" style="border-color:transparent; color:#666; padding:6px 12px; margin-left: 15px; font-size: 1.1rem; border-radius: 8px;" onclick="window.deleteItem('${item.id}')" title="Remove Article">
                            <i class="fa-solid fa-xmark"></i>
                        </button>
                    </div>

                    <div id="body-${item.id}" style="color:#ddd; font-size:1rem; line-height:1.6; overflow-y:auto; padding-right:10px; margin-bottom:20px; flex:1;" class="custom-scroll">
                        ${item.body}
                        <hr style="border:0; border-top:1px solid rgba(255,255,255,0.05); margin:20px 0;">
                        <p style="font-size:0.8rem; color:#666;">SEO Description: <span id="seo-${item.id}">${item.seo_desc || "None"}</span></p>
                    </div>

                    <div style="display:flex; gap:15px; padding-top:15px; border-top:1px solid rgba(255,255,255,0.05);">
                        ${actionButtons}
                    </div>
                </div>
            `;
            list.appendChild(div);
        });
        window.updateSelection();
    }

    window.editItem = async (id) => {
        const queue = await api("/api/queue");
        // FIX: use == instead of === because id parameter is a string but a.id is a number
        const item = queue.find(a => a.id == id);
        if (!item) return;

        document.getElementById("edit-article-id").value = id;
        document.getElementById("edit-title").value = item.title;
        document.getElementById("edit-body").value = item.body;
        document.getElementById("edit-seo").value = item.seo_desc || "";
        
        openEditModal();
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
            showToast("Article updated!");
            closeEditModal();
            fetchQueue();
        } else {
            showToast("Update failed!", "danger");
        }
    };

    window.publishItem = async (id) => {
        showToast("Publishing to WordPress...", "info");
        const res = await api("/api/queue/publish", "POST", { id });
        if (res) { showToast("Published successfully!"); fetchQueue(); }
        else { showToast("Publish failed!", "danger"); }
    };

    window.deleteItem = async (id) => {
        await api("/api/queue/delete", "POST", { id });
        fetchQueue();
    };        window.toggleAllQueue = (el) => {
        const checkboxes = document.querySelectorAll('.queue-checkbox');
        checkboxes.forEach(cb => cb.checked = el.checked);
        window.updateSelection();
    };

    window.updateSelection = () => {
                const checkedCount = document.querySelectorAll('.queue-checkbox:checked').length;
        const btn = document.getElementById('delete-selected-btn');
        const countSpan = document.getElementById('selection-count');
        const selectAllCb = document.getElementById('select-all-queue');
        
        if(btn) btn.style.display = checkedCount > 0 ? 'inline-block' : 'none';
        if(countSpan) countSpan.innerHTML = `<strong style="color: #fff;">${checkedCount}</strong> selected`;
        
        const totalCount = document.querySelectorAll('.queue-checkbox').length;
        if(selectAllCb && totalCount > 0) {
            selectAllCb.checked = (checkedCount === totalCount);
        }
    };

    window.clearQueue = async () => {
        if(!confirm("Are you sure you want to delete ALL articles from the queue?")) return;
        await api("/api/queue/clear", "POST");
        fetchQueue();
    };

    window.deleteSelected = async () => {
        const checked = document.querySelectorAll('.queue-checkbox:checked');
        if(checked.length === 0) return;
        if(!confirm("Delete " + checked.length + " selected articles?")) return;
        
        const ids = Array.from(checked).map(cb => cb.value);
        await api("/api/queue/delete_multiple", "POST", { ids });
        fetchQueue();
    };

    // --- Analytics ---
    async function fetchAnalytics() {
        const data = await api("/api/analytics");
        const div = document.getElementById("analytics-content");
        if (!data || !div) return;
        
        div.innerHTML = "";
        const today = new Date().toISOString().split('T')[0];
        const todayCount = (data.daily_stats && data.daily_stats[today]) || 0;
        addAnalyticCard(div, "Today's Articles", todayCount, "fa-calendar-day", "#3b82f6");
        
        if (data.ai_usage) {
            const total = (data.ai_usage.chatgpt || 0) + (data.ai_usage.gemini || 0);
            addAnalyticCard(div, "Total AI Generations", total, "fa-microchip", "#10b981");
        }
        
        if (data.topic_performance) {
            const top = Object.entries(data.topic_performance).sort((a,b) => b[1]-a[1])[0];
            addAnalyticCard(div, "Top Topic", top ? top[0] : "None", "fa-star", "#f59e0b");
        }
    }

    function addAnalyticCard(parent, title, value, icon, color) {
        const card = document.createElement("div");
        card.className = "glass-panel";
        card.style = "padding:20px; text-align:center; flex:1; min-width:150px;";
        card.innerHTML = `<i class="fa-solid ${icon}" style="color:${color}; font-size:1.5rem;"></i><p style="color:#888; font-size:0.8rem; margin:10px 0 5px 0;">${title}</p><h2>${value}</h2>`;
        parent.appendChild(card);
    }

    // --- Logs ---
    async function fetchLogs() {
        const res = await api("/api/logs");
        const out = document.getElementById("log-output");
        if (res && out) {
            out.innerText = res.logs || "No logs yet...";
            out.scrollTop = out.scrollHeight;
        }
    }

    function showToast(msg, type = "success") {
        const c = document.getElementById("toast-container");
        if(!c) return;
        const t = document.createElement("div");
        t.className = `toast toast-${type} show`;
        t.innerText = msg;
        c.appendChild(t);
        setTimeout(() => t.remove(), 3000);
    }

    function updateCountdowns() {
        document.querySelectorAll(".countdown-timer").forEach(el => {
            const targetStr = el.dataset.time;
            if (!targetStr || targetStr === "undefined") {
                el.innerHTML = "Calculating...";
                return;
            }
            
            const target = parseInt(targetStr);
            if (isNaN(target)) {
                el.innerHTML = "Calculating...";
                return;
            }
            
            const now = new Date().getTime();
            const diff = target - now;

            if (diff <= 0) {
                el.innerHTML = "Next Cycle...";
                return;
            }

            const h = Math.floor(diff / (1000 * 60 * 60));
            const m = Math.floor((diff % (1000 * 60 * 60)) / (1000 * 60));
            const s = Math.floor((diff % (1000 * 60)) / 1000);

            el.innerHTML = `${h > 0 ? h + 'h ' : ''}${m}m ${s}s`;
        });
    }

    loadSettings();
    checkStatus();
    setInterval(checkStatus, 5000);
    setInterval(updateCountdowns, 1000);
    setInterval(() => { 
        if(document.getElementById("logs").classList.contains("active")) fetchLogs(); 
        if(document.getElementById("queue").classList.contains("active")) fetchQueue();
    }, 10000);
});
