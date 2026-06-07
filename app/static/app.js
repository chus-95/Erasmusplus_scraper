const qs = (selector, root = document) => root.querySelector(selector);
let appInitialized = false;
let aiStatus = null;

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function pretty(data) {
  return JSON.stringify(data, null, 2);
}

function friendlyPayload(payload) {
  if (payload?.status === "saved" && payload?.profile) {
    return profileSummary(payload);
  }
  if (payload?.message) return payload.message;
  if (payload?.status === "imported") {
    const warnings = Array.isArray(payload.warnings) && payload.warnings.length ? ` Revisar: ${payload.warnings.join(" ")}` : "";
    return `Curso SALTO importado: ${payload.title || payload.external_id}. Match ${payload.score ?? 0}.${warnings}`;
  }
  if (payload?.status === "success" && Object.prototype.hasOwnProperty.call(payload, "total_seen")) {
    const label = Object.prototype.hasOwnProperty.call(payload, "detail_errors") ? "ofertas SALTO" : "proyectos";
    const extra = payload.detail_errors ? ` Errores de detalle: ${payload.detail_errors}.` : "";
    return `Búsqueda completada. He revisado ${payload.total_seen} ${label}.${extra}`;
  }
  if (payload?.status === "pdf_downloaded") {
    return "Oportunidad guardada. La ficha del proyecto se ha descargado para trabajar la candidatura.";
  }
  if (payload?.content) return payload.content;
  if (payload?.form_id) {
    const total = Array.isArray(payload.questions) ? payload.questions.length : 0;
    return `Formulario analizado. He detectado ${total} campos y el asistente ya puede ayudarte a redactar respuestas.`;
  }
  return typeof payload === "string" ? payload : "Acción completada.";
}

function profileSummary(payload) {
  const profile = payload.profile || payload;
  const person = profile.person || {};
  const needed = (profile.partner_preferences?.needed_roles || []).slice(0, 2).join(", ") || "organización elegible";
  const topics = (profile.preferred_topics || []).slice(0, 5).join(", ") || "pendiente";
  const expertise = (profile.expertise || []).slice(0, 6).join(", ") || "pendiente";
  const groups = (profile.target_groups || []).slice(0, 4).join(", ") || "pendiente";
  const lines = [
    "Perfil actualizado.",
    `Persona: ${person.name || "pendiente"}`,
    `País / rol: ${person.country || "pendiente"} / ${person.role || "pendiente"}`,
    `Busca: ${needed}`,
    `Temas: ${topics}`,
    `Experiencia: ${expertise}`,
    `Colectivos: ${groups}`,
  ];
  if (Array.isArray(payload.next_questions) && payload.next_questions.length) {
    lines.push("Preguntas siguientes:");
    payload.next_questions.forEach((question, index) => lines.push(`${index + 1}. ${question}`));
  } else {
    lines.push("Siguiente paso: buscar trainings SALTO o oportunidades abiertas.");
  }
  return lines.join("\n");
}

async function submitForm(form) {
  const target = qs(form.dataset.ajaxTarget);
  if (target) target.textContent = "Trabajando...";
  const response = await fetch(form.action, {
    method: form.method || "POST",
    body: new FormData(form),
  });
  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) {
    throw new Error(typeof payload === "string" ? payload : payload.detail || "Error en la solicitud");
  }
  if (target) target.textContent = friendlyPayload(payload);
  return payload;
}

function wireAjaxForms() {
  document.addEventListener("submit", async (event) => {
    const form = event.target.closest("form[data-ajax-target]");
    if (!form) return;
    event.preventDefault();
    try {
      const payload = await submitForm(form);
      if (payload?.profile) updateProfileView(payload.profile);
      if (payload?.reference) setChatReference(payload.reference);
      if (payload?.form_id) setChatFormId(payload.form_id);
      if (payload?.form_id) {
        const textarea = qs("#chat-form textarea[name='message']");
        if (textarea) textarea.value = "Redacta respuestas para el formulario analizado usando mi perfil y el proyecto seleccionado.";
      }
      if (payload?.status === "success" && Object.prototype.hasOwnProperty.call(payload, "total_seen")) {
        window.location.hash = Object.prototype.hasOwnProperty.call(payload, "detail_errors") ? "trainings" : "matches";
        window.location.reload();
      }
      if (payload?.status === "imported") {
        window.location.hash = "trainings";
        window.location.reload();
      }
      if (payload?.status === "pdf_downloaded") {
        window.location.hash = "partners";
        window.location.reload();
      }
    } catch (error) {
      const target = qs(form.dataset.ajaxTarget);
      if (target) target.textContent = error.message;
    }
  });
}

function updateProfileView(profile) {
  const person = profile.person || {};
  const needed = (profile.partner_preferences?.needed_roles || [])[0] || "organización elegible";
  setText("[data-profile-name]", person.name || "Sin nombre todavía");
  setText("[data-profile-country]", person.country || "Pendiente");
  setText("[data-profile-role]", person.role || "Pendiente");
  setText("[data-profile-needed]", needed);
  setText("[data-profile-route]", `${person.country || "país pendiente"} / ${person.role || "rol pendiente"}`);
  setInput("input[name='person_country']", person.country || "");
  setInput("input[name='person_role']", person.role || "");
}

function setText(selector, value) {
  document.querySelectorAll(selector).forEach((node) => {
    node.textContent = value;
  });
}

function setInput(selector, value) {
  document.querySelectorAll(selector).forEach((node) => {
    node.value = value;
  });
}

function setChatReference(reference) {
  const input = qs("#chat-reference");
  if (input && reference) input.value = reference;
  const visibleReference = qs(".application-form input[name='reference']");
  if (visibleReference && reference) visibleReference.value = reference;
}

function setChatTraining(trainingId) {
  const input = qs("#chat-training-id");
  if (input && trainingId) input.value = trainingId;
}

function setChatFormId(formId) {
  const input = qs("#chat-form-id");
  if (input && formId) input.value = formId;
}

function wireProjectButtons() {
  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("[data-chat-reference]");
    if (!trigger) return;
    setChatReference(trigger.dataset.chatReference);
    const textarea = qs("#chat-form textarea[name='message']");
    if (textarea) {
      const organisation = trigger.dataset.chatOrganisation;
      textarea.value = organisation
        ? `Ayudame a contactar con ${organisation}. Explica por que encajo como persona y que debo preguntar para poder aplicar a Erasmus+.`
        : "Ayudame a aplicar a este proyecto. Resume el encaje, dime que organización necesito encontrar, que datos faltan y prepara los próximos pasos.";
      textarea.focus();
    }
    const assistant = qs(".assistant-panel");
    if (assistant && window.innerWidth < 1180) assistant.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  document.addEventListener("click", (event) => {
    const trigger = event.target.closest("[data-chat-training]");
    if (!trigger) return;
    setChatTraining(trigger.dataset.chatTraining);
    const textarea = qs("#chat-form textarea[name='message']");
    if (textarea) {
      textarea.value =
        trigger.dataset.chatTrainingMode === "pathways"
          ? "Este training no parece directamente para mi? Dame rutas alternativas reales: como acercarme a European Solidarity Corps, que organizaciones contactar, que experiencia construir y que trainings puente buscar."
          : "Ayudame a aplicar a este training SALTO. Resume el encaje con mi perfil, riesgos de elegibilidad, datos que faltan y próximos pasos.";
      textarea.focus();
    }
    const assistant = qs(".assistant-panel");
    if (assistant && window.innerWidth < 1180) assistant.scrollIntoView({ behavior: "smooth", block: "start" });
  });
}

function wireChat() {
  const form = qs("#chat-form");
  const log = qs("#chat-log");
  if (!form || !log) return;
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    const message = String(data.get("message") || "").trim();
    if (!message) return;
    appendMessage(log, "user", message);
    const pending = appendMessage(log, "assistant", "Pensando con tu perfil y el contexto seleccionado. Con Ollama local puede tardar unos segundos...");
    try {
      const response = await fetch(form.action, { method: "POST", body: data });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "No se pudo responder");
      pending.innerHTML = renderAssistantMessage(payload);
      form.querySelector("textarea[name='message']").value = "";
    } catch (error) {
      pending.textContent = error.message;
    }
    log.scrollTop = log.scrollHeight;
  });
}

function wireAIConfig() {
  const providerSelect = qs("#ai-provider-select");
  const modelSelect = qs("#ai-model-select");
  const refreshButton = qs("#refresh-ollama-models");
  if (!providerSelect || !modelSelect) return;

  const applyStatus = (status) => {
    aiStatus = status;
    if (!providerSelect.dataset.userSelected) {
      providerSelect.value = status.configured_provider || status.provider || "none";
    }
    updateAIModel(status);
    updateAIKeyFields();
    updateAIStatusLine(status);
  };

  providerSelect.addEventListener("change", () => {
    providerSelect.dataset.userSelected = "true";
    updateAIModel(aiStatus);
    updateAIKeyFields();
    updateAIStatusLine(aiStatus);
  });
  refreshButton?.addEventListener("click", async () => {
    await loadAIStatus(applyStatus);
  });
  loadAIStatus(applyStatus);
}

async function loadAIStatus(onStatus) {
  const statusLine = qs("#ai-status-line");
  if (statusLine) statusLine.textContent = "Revisando proveedor y modelos...";
  try {
    const response = await fetch("/api/ai/status");
    const status = await response.json();
    if (!response.ok) throw new Error(status.detail || "No se pudo cargar la configuración de IA");
    onStatus(status);
  } catch (error) {
    if (statusLine) statusLine.textContent = `No se pudo consultar IA: ${error.message}`;
  }
}

function updateAIModel(status) {
  const providerSelect = qs("#ai-provider-select");
  const modelSelect = qs("#ai-model-select");
  const provider = providerSelect?.value || "none";
  const defaults = {
    none: "",
    ollama: status?.ollama_model || "",
    openai: status?.openai_model || "gpt-4.1-mini",
    anthropic: status?.anthropic_model || "claude-sonnet-4-5-20250929",
  };
  const remoteModels = {
    openai: uniqueModels([defaults.openai, "gpt-4.1-mini", "gpt-4o-mini"]),
    anthropic: uniqueModels([defaults.anthropic, "claude-sonnet-4-5-20250929", "claude-haiku-4-5-20251001"]),
  };
  const knownModels =
    provider === "ollama"
      ? uniqueModels([...(status?.ollama_models || []), defaults.ollama].filter(Boolean))
      : remoteModels[provider] || [];
  if (!modelSelect) return;
  const previous = modelSelect.value;
  modelSelect.innerHTML = knownModels.length
    ? knownModels.map((model) => `<option value="${escapeHtml(model)}">${escapeHtml(model)}</option>`).join("")
    : '<option value="">Sin modelo</option>';
  if (previous && knownModels.includes(previous)) {
    modelSelect.value = previous;
  } else {
    modelSelect.value = knownModels[0] || "";
  }
}

function uniqueModels(models) {
  return [...new Set(models.filter(Boolean))];
}

function updateAIKeyFields() {
  const provider = qs("#ai-provider-select")?.value || "none";
  const keyDetails = qs(".ai-key-details");
  if (keyDetails && ["openai", "anthropic"].includes(provider)) keyDetails.open = true;
  setText("#ai-provider-badge", provider);
}

function updateAIStatusLine(status) {
  const statusLine = qs("#ai-status-line");
  if (!statusLine) return;
  const provider = qs("#ai-provider-select")?.value || "none";
  if (provider === "ollama") {
    const models = status?.ollama_models || [];
    statusLine.textContent = models.length
      ? `Ollama local: ${models.length} modelos detectados${status?.detected_ollama_url ? ` en ${status.detected_ollama_url}` : ""}.`
      : `Ollama local sin modelos detectados${status?.ollama_error ? `: ${status.ollama_error}` : "."}`;
  } else if (provider === "openai") {
    statusLine.textContent = status?.openai_configured ? "OpenAI configurado por entorno." : "OpenAI necesita OPENAI_API_KEY o una key temporal.";
  } else if (provider === "anthropic") {
    statusLine.textContent = status?.anthropic_configured ? "Claude configurado por entorno." : "Claude necesita ANTHROPIC_API_KEY o una key temporal.";
  } else {
    statusLine.textContent = "Modo sin IA: usa respuestas determinísticas locales.";
  }
}

function wireFileInputs() {
  document.addEventListener("change", (event) => {
    const input = event.target.closest(".file-input");
    if (!input) return;
    const label = qs(`#${input.id}-name`);
    if (label) label.textContent = input.files?.[0]?.name || "Sin archivo seleccionado";
  });
}

function appendMessage(log, role, text) {
  const node = document.createElement("div");
  node.className = role === "user" ? "user-message" : "assistant-message";
  node.textContent = text;
  log.appendChild(node);
  log.scrollTop = log.scrollHeight;
  return node;
}

function renderAssistantMessage(payload) {
  const missing = (payload.missing_fields || []).length
    ? `<span class="message-meta">Falta en perfil: ${escapeHtml(payload.missing_fields.join(", "))}</span>`
    : "";
  const sources = (payload.sources || []).length
    ? `<span class="message-meta">Fuentes: ${escapeHtml(payload.sources.join(", "))}</span>`
    : "";
  const suggestions = (payload.suggestions || []).length
    ? `<span class="message-meta">Siguiente: ${escapeHtml(payload.suggestions.join(" "))}</span>`
    : "";
  return `${escapeHtml(payload.answer)}<span class="message-meta">Proveedor: ${escapeHtml(payload.provider)}</span>${sources}${missing}${suggestions}`;
}

function initApp() {
  if (appInitialized) return;
  appInitialized = true;
  wireAjaxForms();
  wireProjectButtons();
  wireChat();
  wireAIConfig();
  wireFileInputs();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initApp);
} else {
  initApp();
}
