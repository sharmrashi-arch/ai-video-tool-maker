const $ = (sel) => document.querySelector(sel);

const STEP_ORDER = ["script", "images", "voice", "render", "done"];

const EXAMPLE_PROMPTS = {
  horror: {
    text: "Ek chhote gaon mein raat ke 2 baje ek ladki ko apne purane ghar ki chhat par kuch aawazein sunai deti hain. Woh upar jaati hai aur wahan ek purani kursi apne aap hilti hui milti hai... phir usse ek aisi sachai pata chalti hai jo sabko hila de.",
    style: "horror",
  },
  story: {
    text: "Ek garib ladka jo kabaad mein se toote hue khilone theek karke bechta tha. Ek din use ek aisa purana khilona milta hai jo uski zindagi hamesha ke liye badal deta hai.",
    style: "story",
  },
  mythology: {
    text: "Hastinapur ka ek yuva yoddha jo apne gaon ki raksha ke liye ek aisi divya shakti se ladta hai jise koi dekh nahi sakta.",
    style: "mythology",
  },
  motivational: {
    text: "Ek ladki jo har baar exam mein fail hoti thi, sabne usse haar maan ne ko kaha, lekin usne apna tareeqa badla aur ek din sabko hairan kar diya.",
    style: "motivational",
  },
  cinematic3d: {
    text: "Ek chhota robot jo kho gaye hue chand ko dhoondhne ke liye ek lambi yatra par nikal padta hai.",
    style: "cinematic3d",
  },
  documentary: {
    text: "Samundar ke andar ek aisa raaz jo sau saal se kisi ne nahi dekha, aur ek chhoti si submarine usse dhoondhne nikli hai.",
    style: "documentary",
  },
};

const CHARACTER_DESCRIPTION =
  "a young Indian woman Meera with long black hair, wearing a red kurta and a blue dupatta";

const JSON_SCENE_BITS = [
  ["रात के ठीक दो बजे मीरा को अपने पुराने घर की छत से किसी के रोने की आवाज़ सुनाई दी।",
    "standing at the bottom of a dark wooden staircase inside an old haveli, looking up toward the terrace at night, moonlight through a broken window, dust in the air"],
  ["वह डरते हुए सीढ़ियों से ऊपर गई, हर कदम पर पुरानी लकड़ी चरमरा रही थी।",
    "climbing an old creaky wooden staircase in a dark haveli, holding a small flashlight, long shadows on the walls, dust particles in the light beam"],
  ["छत पर एक बूढ़ी औरत सफेद साड़ी में पीठ करके बैठी थी और धीरे-धीरे रो रही थी।",
    "seen from behind, an old woman in a white saree sitting on a deserted rooftop at night, crying quietly, pale moonlight, thick fog around her"],
  ["मीरा ने काँपती आवाज़ में पूछा, 'आप कौन हैं?' और वह औरत धीरे से मुड़ी।",
    "standing frozen with a frightened face, while the old woman in a white saree slowly turns her head toward her on the moonlit rooftop"],
  ["उसका चेहरा था ही नहीं, सिर्फ़ चिकनी सफेद त्वचा और दो खाली आँखें थीं।",
    "extreme close-up of the old woman in a white saree with a faceless pale white head and two hollow dark eyes, fog swirling around her"],
  ["वह औरत उठी और सीधे मीरा की ओर बढ़ने लगी, हवा ठंडी हो गई।",
    "the faceless old woman in a white saree rising and walking slowly toward her on the rooftop, arms slightly raised, cold blue mist, terrifying atmosphere"],
  ["मीरा भागी और सीढ़ियों पर पीछे मुड़कर देखा, वह औरत गायब थी।",
    "running down the dark wooden staircase in panic, looking back over her shoulder, the rooftop completely empty behind her, motion blur"],
  ["काँपते हाथों से उसने अपना फ़ोन निकाला, स्क्रीन पर माँ का मैसेज था — 'छत पर मत जाना।'",
    "holding a glowing smartphone with trembling hands at the bottom of the staircase, face lit only by the phone screen, wide terrified eyes"],
  ["तभी पीछे से उसी औरत की आवाज़ आई — 'तू बहुत देर कर दी, मीरा।'",
    "looking up in terror as the faceless old woman in a white saree appears again at the top of the staircase, fog pouring down the steps"],
  ["मीरा ने पलटकर देखा, और उसकी चीख छत की दीवारों में गूँज गई... क्योंकि वह औरत अब मीरा के चेहरे वाली थी।",
    "final shock reveal, the woman in the white saree now standing on the rooftop with Meera's face, frozen scream on her lips, both looking into a cracked mirror"],
];

const EXAMPLE_JSON = JSON.stringify(
  {
    title: "छत पर औरत",
    style: "horror",
    character_description: CHARACTER_DESCRIPTION,
    scenes: JSON_SCENE_BITS.map(([narration, moment]) => ({
      narration,
      image_prompt:
        `${CHARACTER_DESCRIPTION}, ${moment}, cinematic horror film still, deep shadows, fog, ` +
        `desaturated cold tones, dramatic low-key lighting, vertical 9:16 composition, ` +
        `main subject centered, no text, no letters, no watermark, no captions, no borders`,
    })),
  },
  null,
  2
);

const state = { jobId: null, timer: null, videoUrlLoaded: null };

function setChip(selector, ok, title) {
  const el = $(selector);
  el.classList.toggle("ok", !!ok);
  el.classList.toggle("bad", !ok);
  el.title = title || "";
}

async function loadConfig() {
  try {
    const res = await fetch("/api/config");
    const cfg = await res.json();
    const styleSelect = $("#style");
    styleSelect.innerHTML = "";
    (cfg.styles || []).forEach((style) => {
      const option = document.createElement("option");
      option.value = style.id;
      option.textContent = style.label;
      styleSelect.appendChild(option);
    });

    setChip("#chipGemini", cfg.gemini, cfg.gemini ? `Gemini (${cfg.gemini_model})` : "GEMINI_API_KEY missing");
    setChip("#chipCloudflare", cfg.cloudflare, cfg.cloudflare ? "Cloudflare FLUX" : "CF_ACCOUNT_ID / CF_API_TOKEN missing");
    const providers = cfg.voice_providers || [];
    setChip(
      "#chipVoice",
      providers.length > 0,
      providers.length ? "Voice: " + providers.join(" + ") : "Cartesia / ElevenLabs keys missing"
    );

    const missing = [];
    if (!cfg.gemini) missing.push("GEMINI_API_KEY (prompt mode ke liye)");
    if (!cfg.cloudflare) missing.push("CF_ACCOUNT_ID + CF_API_TOKEN (images)");
    if (!providers.length) missing.push("CARTESIA_API_KEY + CARTESIA_VOICE_ID ya ELEVENLABS wale (voice)");
    if (!cfg.font) missing.push("caption font (assets/fonts mein .ttf)");

    if (missing.length) {
      const banner = $("#warnBanner");
      banner.hidden = false;
      banner.innerHTML =
        "<b>Keys / setup missing:</b> " + missing.join(", ") + ". <code>.env</code> mein bharo aur app restart karo.";
    }
  } catch (err) {
    console.error("config load fail", err);
  }
}

function resetSteps() {
  document.querySelectorAll("#steps li").forEach((li) => li.classList.remove("active", "complete", "failed"));
}

function renderSteps(job) {
  const current = STEP_ORDER.indexOf(job.step);
  const finished = job.status === "done";
  document.querySelectorAll("#steps li").forEach((li) => {
    const index = STEP_ORDER.indexOf(li.dataset.step);
    li.classList.remove("active", "complete", "failed");
    if (finished || (current > -1 && index < current)) {
      li.classList.add("complete");
    } else if (index === current) {
      li.classList.add(job.status === "error" ? "failed" : "active");
    }
  });
}

function setBusy(busy) {
  const btn = $("#generateBtn");
  btn.disabled = busy;
  btn.innerHTML = busy
    ? '<span class="spinner-inline"></span> Video ban rahi hai...'
    : "<span>✨</span> Video banao";
}

function showJobError(message) {
  $("#jobTitle").textContent = "Video nahi ban paayi";
  $("#jobMessage").textContent = "";
  const box = $("#errorBox");
  box.hidden = false;
  box.textContent = message || "Kuch galat ho gaya.";
}

function renderScript(script) {
  const wrap = $("#scriptContent");
  wrap.innerHTML = "";
  if (!script || !Array.isArray(script.scenes)) return;
  script.scenes.forEach((scene, index) => {
    const item = document.createElement("div");
    item.className = "scene-item";

    const narration = document.createElement("div");
    narration.className = "scene-narr";
    narration.textContent = `${index + 1}. ${scene.narration}`;

    const prompt = document.createElement("div");
    prompt.className = "scene-prompt";
    prompt.textContent = scene.image_prompt;

    item.appendChild(narration);
    item.appendChild(prompt);
    wrap.appendChild(item);
  });
}

function renderJob(job) {
  const progress = Math.max(0, Math.min(100, Number(job.progress) || 0));
  $("#progressFill").style.width = progress + "%";
  $("#jobPct").textContent = progress + "%";
  $("#jobTitle").textContent =
    job.title || (job.status === "done" ? "Video taiyar hai!" : "Video ban rahi hai...");
  $("#jobMessage").textContent = job.message || "";
  renderSteps(job);

  const thumbs = $("#thumbs");
  const images = job.images || [];
  if (images.length) {
    thumbs.hidden = false;
    if (thumbs.querySelectorAll("img").length !== images.length) {
      thumbs.innerHTML = "";
      images.forEach((src) => {
        const img = document.createElement("img");
        img.src = src;
        img.alt = "scene";
        img.loading = "lazy";
        thumbs.appendChild(img);
      });
    }
  }

  if (job.status === "error") {
    $("#doneBox").hidden = true;
    showJobError(job.error);
    return;
  }

  $("#errorBox").hidden = true;

  if (job.status === "done" && job.video_url) {
    $("#doneBox").hidden = false;
    if (state.videoUrlLoaded !== job.video_url) {
      state.videoUrlLoaded = job.video_url;
      const player = $("#videoPlayer");
      player.src = job.video_url;
      player.load();

      const link = $("#downloadLink");
      link.href = job.video_url;
      const safeTitle = (job.title || "video").replace(/[^\w\u0900-\u097F-]+/g, "_").slice(0, 40) || "video";
      link.setAttribute("download", safeTitle + ".mp4");

      $("#videoMeta").textContent =
        `⏱ ${job.duration || "?"} sec • 🎙 ${job.provider || "voice"} • 1080×1920`;
      renderScript(job.script);
    }
  }
}

async function fetchJob() {
  if (!state.jobId) return;
  try {
    const res = await fetch(`/api/job/${state.jobId}`);
    if (!res.ok) return;
    const job = await res.json();
    renderJob(job);
    if (job.status === "done" || job.status === "error") {
      if (state.timer) {
        clearInterval(state.timer);
        state.timer = null;
      }
      setBusy(false);
    }
  } catch (err) {
    /* transient network hiccup - next poll will retry */
  }
}

async function generate() {
  const prompt = $("#prompt").value.trim();
  if (!prompt) {
    showJobError("Pehle prompt ya JSON likho.");
    $("#emptyState").hidden = true;
    $("#jobView").hidden = false;
    $("#doneBox").hidden = true;
    $("#prompt").focus();
    return;
  }

  if (state.timer) {
    clearInterval(state.timer);
    state.timer = null;
  }
  state.videoUrlLoaded = null;

  $("#emptyState").hidden = true;
  $("#jobView").hidden = false;
  $("#doneBox").hidden = true;
  $("#errorBox").hidden = true;
  $("#thumbs").hidden = true;
  $("#thumbs").innerHTML = "";
  $("#jobTitle").textContent = "Job shuru ho raha hai...";
  $("#jobMessage").textContent = "Request bhej rahe hain...";
  $("#jobPct").textContent = "0%";
  $("#progressFill").style.width = "0%";
  resetSteps();

  const player = $("#videoPlayer");
  player.pause();
  player.removeAttribute("src");
  player.load();

  setBusy(true);

  try {
    const res = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, style: $("#style").value }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `Server error (${res.status})`);
    state.jobId = data.job_id;
    state.timer = setInterval(fetchJob, 1000);
    fetchJob();
  } catch (err) {
    showJobError(err.message);
    setBusy(false);
  }
}

function resetToEmpty() {
  if (state.timer) {
    clearInterval(state.timer);
    state.timer = null;
  }
  state.jobId = null;
  state.videoUrlLoaded = null;
  const player = $("#videoPlayer");
  player.pause();
  player.removeAttribute("src");
  player.load();
  $("#jobView").hidden = true;
  $("#emptyState").hidden = false;
  $("#prompt").focus();
  window.scrollTo({ top: 0, behavior: "smooth" });
}

document.addEventListener("DOMContentLoaded", () => {
  loadConfig();

  $("#generateBtn").addEventListener("click", generate);

  document.querySelectorAll(".chip-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const example = EXAMPLE_PROMPTS[btn.dataset.example];
      if (!example) return;
      $("#prompt").value = example.text;
      const styleSelect = $("#style");
      if ([...styleSelect.options].some((option) => option.value === example.style)) {
        styleSelect.value = example.style;
      }
      $("#prompt").focus();
    });
  });

  $("#jsonBtn").addEventListener("click", () => {
    $("#prompt").value = EXAMPLE_JSON;
    const styleSelect = $("#style");
    if ([...styleSelect.options].some((option) => option.value === "horror")) {
      styleSelect.value = "horror";
    }
    $("#prompt").focus();
    $("#prompt").scrollTop = 0;
  });

  $("#againBtn").addEventListener("click", resetToEmpty);

  $("#prompt").addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      generate();
    }
  });
});
