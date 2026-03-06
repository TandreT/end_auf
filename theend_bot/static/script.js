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

    async function api(url, method = "GET", body = null) {
        try {
            const opt = { method, headers: { "Content-Type": "application/json" } };
            if (body) opt.body = JSON.stringify(body);
            const res = await fetch(url, opt);
            return res.ok ? await res.json() : null;
        } catch (e) { return null; }
    }

    let wpCategories = [];

    async function fetchWPCategories() {
        const cats = await api("/api/wp/categories");
        if (cats && Array.isArray(cats)) {
            wpCategories = cats;
        }
    }

    function gatherAllSettings() {
        const topics = [];
        document.querySelectorAll(".topic-item").forEach(row => {
            const sourceType = row.querySelector(".t-source").value;
            const val = row.querySelector(".t-val").value;
            const topicId = row.dataset.id;
            
            topics.push({
                id: topicId ? parseInt(topicId) : null,
                name: row.querySelector(".t-name").value,
                source: sourceType,
                wp_category_id: parseInt(row.querySelector(".t-wp").value) || 1,
                google_topic: sourceType === "google" ? val : "",
                url: sourceType === "yahoo" ? val : ""
            });
        });

        return {
            wordpress: {
                url: document.getElementById("wp_url").value,
                username: document.getElementById("wp_username").value,
                app_password: document.getElementById("wp_app_password").value
            },
            ai: { tool: document.getElementById("ai_tool").value },
            bot: { auto_publish: document.getElementById("auto_publish").checked },
            topics: topics,
            prompts: {
                article: document.getElementById("prompt_article") ? document.getElementById("prompt_article").value : "",
                title: document.getElementById("prompt_title") ? document.getElementById("prompt_title").value : "",
                seo: document.getElementById("prompt_seo") ? document.getElementById("prompt_seo").value : "",
                fact_check: document.getElementById("prompt_fact_check") ? document.getElementById("prompt_fact_check").value : ""
            }
        };
    }

    async function loadSettings() {
        await fetchWPCategories();
        const s = await api("/api/settings");
        if (!s) return;
        if (s.wordpress) {
            document.getElementById("wp_url").value = s.wordpress.url || "";
            document.getElementById("wp_username").value = s.wordpress.username || "";
            document.getElementById("wp_app_password").value = s.wordpress.app_password || "";
            document.getElementById("dash-wp-url").innerText = s.wordpress.url || "Նշված չէ";
        }
        if (s.ai) {
            document.getElementById("ai_tool").value = s.ai.tool || "chatgpt";
            document.getElementById("dash-ai-tool").innerText = (s.ai.tool || "chatgpt").toUpperCase();
        }
        if (s.bot) document.getElementById("auto_publish").checked = s.bot.auto_publish !== false;
        if (s.prompts) {
            if(document.getElementById("prompt_article")) document.getElementById("prompt_article").value = s.prompts.article || "";
            if(document.getElementById("prompt_title")) document.getElementById("prompt_title").value = s.prompts.title || "";
            if(document.getElementById("prompt_seo")) document.getElementById("prompt_seo").value = s.prompts.seo || "";
            if(document.getElementById("prompt_fact_check")) document.getElementById("prompt_fact_check").value = s.prompts.fact_check || "";
        }
        renderTopics(s.topics || []);
        const manualTopic = document.getElementById("manual-topic");
        if(manualTopic) manualTopic.innerHTML = (s.topics || []).map(t => `<option value="${t.name}">${t.name}</option>`).join("");
    }

    function renderTopics(topics) {
        const list = document.getElementById("topics-list");
        list.innerHTML = "";
        topics.forEach(t => addTopicRow(t));
    }

    function addTopicRow(data = {}) {
        const list = document.getElementById("topics-list");
        const div = document.createElement("div");
        div.className = "topic-item";
        if (data.id) div.dataset.id = data.id;

        const catOptions = wpCategories.map(c => 
            `<option value="${c.id}" ${data.wp_category_id == c.id ? 'selected' : ''}>${c.name}</option>`
        ).join("");
        
        const currentSource = data.source || 'google';
        const valLabel = currentSource === "google" ? "TAG / SECTION ID" : "RSS / SECTION URL";

        div.style = "display: grid; grid-template-columns: 1fr 0.3fr 0.8fr 0.8fr 1.5fr auto; gap: 10px; align-items: end;";
        div.innerHTML = `
            <div class="topic-field"><label>ԱՆՈՒՆ</label><input type="text" class="t-name" value="${data.name || ''}" placeholder="Օր.՝ Tech"></div>
            <div class="topic-field"><label>ID</label><input type="number" class="t-wp" value="${data.wp_category_id || 1}" style="padding: 11px 5px; text-align: center;"></div>
            <div class="topic-field"><label>ԿԱՏԵԳՈՐԻԱ</label>
                <select class="t-cat-select">
                    <option value="">-- Ընտրել --</option>
                    ${catOptions}
                </select>
            </div>
            <div class="topic-field"><label>ԱՂԲՅՈՒՐ</label>
                <select class="t-source">
                    <option value="google" ${currentSource === 'google' ? 'selected' : ''}>Google News</option>
                    <option value="yahoo" ${currentSource === 'yahoo' ? 'selected' : ''}>Yahoo RSS</option>
                </select>
            </div>
            <div class="topic-field"><label class="t-val-label">${valLabel}</label><input type="text" class="t-val" value="${data.google_topic || data.url || ''}"></div>
            <button class="remove-topic-btn" title="Ջնջել"><i class="fa-solid fa-trash"></i></button>
        `;
        
        // Sync Logic: Dropdown to ID input
        const catSelect = div.querySelector(".t-cat-select");
        const idInput = div.querySelector(".t-wp");
        catSelect.onchange = () => {
            if (catSelect.value) idInput.value = catSelect.value;
        };
        
        // Sync Logic: ID input to Dropdown (if match found)
        idInput.oninput = () => {
            catSelect.value = Array.from(catSelect.options).some(o => o.value == idInput.value) ? idInput.value : "";
        };

        // Dynamic Label Update
        const sourceSelect = div.querySelector(".t-source");
        const labelEl = div.querySelector(".t-val-label");
        sourceSelect.onchange = () => {
            labelEl.innerText = sourceSelect.value === "google" ? "TAG / SECTION ID" : "RSS / SECTION URL";
        };

        // Remove functionality
        div.querySelector(".remove-topic-btn").onclick = () => {
            div.classList.add("removing");
            setTimeout(() => div.remove(), 300);
        };

        list.appendChild(div);
        
        // Trigger animation
        setTimeout(() => div.classList.add("visible"), 10);
    }

    document.getElementById("add-topic-btn").onclick = () => addTopicRow();
    document.getElementById("save-topics-btn").onclick = async () => {
        const res = await api("/api/settings", "POST", gatherAllSettings());
        if (res) showToast("Աղբյուրները պահպանվեցին:");
    };
    document.getElementById("save-prompts-btn").onclick = async () => {
        const res = await api("/api/settings", "POST", gatherAllSettings());
        if (res) showToast("Հրահանգները պահպանվեցին:");
    };
    document.getElementById("settings-form").onsubmit = async (e) => {
        e.preventDefault();
        const res = await api("/api/settings", "POST", gatherAllSettings());
        if (res) { showToast("Կարգավորումները պահպանվեցին:"); loadSettings(); }
    };

    document.getElementById("manual-scrape-btn").onclick = async () => {
        const url = document.getElementById("manual-url").value;
        const topicName = document.getElementById("manual-topic").value;
        if (!url) { showToast("Մուտքագրեք URL", "warning"); return; }
        document.getElementById("manual-status").style.display = "block";
        const res = await fetch("/api/scrape/manual", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ url, topic_name: topicName })
        });
        document.getElementById("manual-status").style.display = "none";
        if (res.ok) { showToast("Հաջողությամբ ավելացվեց:"); document.getElementById("manual-url").value = ""; }
        else { showToast("Սխալ տեղի ունեցավ", "danger"); }
    };

    const toggleBot = async () => {
        showToast("Բոտի կարգավիճակը փոփոխվում է...", "info");
        await api("/api/bot/toggle", "POST");
        setTimeout(checkStatus, 1500);
    };
    document.getElementById("toggle-bot-btn").onclick = toggleBot;
    document.getElementById("toggle-bot-btn-main").onclick = toggleBot;

    async function checkStatus() {
        const s = await api("/api/bot/status");
        const isRunning = s && s.running;
        const btnH = document.getElementById("toggle-bot-btn");
        const btnM = document.getElementById("toggle-bot-btn-main");
        const dot = document.getElementById("status-dot");
        const txt = document.getElementById("status-text");
        const dtxt = document.getElementById("dash-status");

        if(btnH) {
            btnH.className = isRunning ? "btn btn-danger btn-sm" : "btn btn-primary btn-sm";  
            btnH.innerHTML = isRunning ? '<i class="fa-solid fa-stop"></i> Կանգնեցնել' : '<i class="fa-solid fa-play"></i> Միացնել';
        }
        if(btnM) {
            btnM.className = isRunning ? "btn btn-danger" : "btn btn-primary";
            btnM.innerText = isRunning ? "Կանգնեցնել Բոտը" : "Միացնել Բոտը";
        }
        if(dot) dot.className = isRunning ? "pulse-dot running" : "pulse-dot stopped";
        if(txt) txt.innerText = isRunning ? "Բոտն աշխատում է" : "Բոտը կանգնեցված է";
        if(dtxt) dtxt.innerText = isRunning ? "Ակտիվ" : "Կանգնեցված";
    }

    async function fetchQueue() {
        const data = await api("/api/queue");
        const list = document.getElementById("queue-list");
        if (!data || data.length === 0) {
            list.innerHTML = "<p style='text-align:center; padding:20px;'>Հերթը դատարկ է:</p>";
            return;
        }
        list.innerHTML = data.map(item => `
            <div class="glass-panel" style="margin-bottom:15px; padding:15px;">
                <h3>${item.title || 'No Title'}</h3>
                <p style="font-size:0.8rem; color:#888;">Category: ${item.topic_name || item.category_id || 'Unknown'} | Status: ${item.status || 'pending'}</p>
                <div style="display:flex; gap:10px; margin-top:10px;">
                    <button class="btn btn-outline btn-sm" onclick="window.editItem('${item.id}')">Խմբագրել</button>
                    <button class="btn btn-success btn-sm" onclick="window.publishItem('${item.id}')">Հրապարակել</button>
                </div>
            </div>
        `).join("");
    }

    async function fetchAnalytics() {
        const data = await api("/api/analytics");
        const div = document.getElementById("analytics-content");
        if (!data || !div) return;
        div.innerHTML = `
            <div class="glass-panel" style="padding:20px; flex:1;">
                <h4>Հրապարակված</h4>
                <h2>${data.published_count || 0}</h2>
            </div>
            <div class="glass-panel" style="padding:20px; flex:1;">
                <h4>Սպասող հերթում</h4>
                <h2>${data.pending_count || 0}</h2>
            </div>
        `;
    }

    async function fetchLogs() {
        const res = await api("/api/logs");
        const out = document.getElementById("log-output");
        if (res && out) { out.innerText = res.logs || ""; out.scrollTop = out.scrollHeight; }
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

    window.editItem = async (id) => {
        const queue = await api("/api/queue");
        const item = queue.find(a => a.id === id);
        if (!item) return;
        document.getElementById("edit-article-id").value = id;
        document.getElementById("edit-title").value = item.title;
        document.getElementById("edit-body").value = item.body;
        document.getElementById('edit-modal').style.display = 'block';
    };

    window.saveEdit = async () => {
        const data = {
            id: document.getElementById("edit-article-id").value,
            title: document.getElementById("edit-title").value,
            body: document.getElementById("edit-body").value
        };
        await api("/api/queue/update", "POST", data);
        document.getElementById('edit-modal').style.display = 'none';
        fetchQueue();
    };

    window.publishItem = async (id) => {
        showToast("Հրապարակվում է...", "info");
        await api("/api/queue/publish", "POST", { id });
        fetchQueue();
    };

    loadSettings();
    checkStatus();
    setInterval(checkStatus, 5000);
    setInterval(() => {
        if(document.getElementById("logs").classList.contains("active")) fetchLogs();
        if(document.getElementById("queue").classList.contains("active")) fetchQueue();
    }, 10000);
});
