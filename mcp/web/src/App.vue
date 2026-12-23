<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'

const apiOk = ref(false)
const bridgeOnline = ref(false)
const bridgeAge = ref(null)
const checking = ref(true)
const busy = ref('')
const events = ref([])
const stats = ref(null)
const phrases = ref([])
const device = ref(null)
const photos = ref([])
const visionUrls = ref([])
const lastResult = ref(null)
const livePulse = ref(false)
const streamOk = ref(false)
const photoBusy = ref(false)
const controls = ref({
  volume: 60,
  brightness: 70,
  conversation_mode: 'auto',
  conversation_active: false,
})
const lastSpeak = ref('')
const pendingPhoto = ref(null)
const photoFlash = ref(false)
const chat = ref([])

const echoText = ref('laboratorio pixel')
const addA = ref(37)
const addB = ref(58)
const clock = ref(new Date())
const tab = ref('live')
const tabs = ['live', 'chat', 'photos', 'device', 'tools', 'phrases']
const latestPhoto = computed(() => photos.value[0] || null)
const chatChrono = computed(() => [...chat.value].reverse())

let clockTimer
let retryTimer
let es
let reconnectTimer

const sourceMix = computed(() => stats.value?.by_source || {})
const toolMix = computed(() => stats.value?.by_tool || {})

async function api(path, options) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  const data = await res.json()
  if (!res.ok) throw new Error(data.error || res.statusText)
  return data
}

function onPhotosUpdated(nextPhotos, { forceTab = false } = {}) {
  const prevId = photos.value[0]?.id
  if (nextPhotos) photos.value = nextPhotos
  const nextId = photos.value[0]?.id
  if (nextId && nextId !== prevId) {
    photoFlash.value = true
    tab.value = 'photos'
    setTimeout(() => {
      photoFlash.value = false
    }, 1200)
    pendingPhoto.value = null
  } else if (forceTab && photos.value.length) {
    tab.value = 'photos'
  }
}

function applySnapshot(payload) {
  apiOk.value = true
  if (payload.events) events.value = payload.events
  if (payload.pending_photo) pendingPhoto.value = payload.pending_photo.active ? payload.pending_photo : null
  if (payload.photos) onPhotosUpdated(payload.photos, { forceTab: !!payload.new_photo })
  if (payload.chat) {
    const prev = chat.value[0]?.id
    chat.value = payload.chat
    if (payload.new_chat && chat.value[0]?.id && chat.value[0].id !== prev) {
      if (tab.value === 'live') tab.value = 'chat'
      livePulse.value = true
      setTimeout(() => {
        livePulse.value = false
      }, 450)
    }
  }
  if (payload.stats) {
    stats.value = payload.stats
    bridgeOnline.value = !!payload.stats.bridge?.online
    bridgeAge.value = payload.stats.bridge?.age_sec ?? null
  }
  if (payload.bridge) {
    bridgeOnline.value = !!payload.bridge.online
    bridgeAge.value = payload.bridge.age_sec ?? null
  }
  if (payload.events?.length || payload.photos?.length || payload.new_photo) {
    livePulse.value = true
    setTimeout(() => {
      livePulse.value = false
    }, 450)
  }
}

async function refreshAll() {
  checking.value = true
  try {
    const health = await api('/api/health')
    apiOk.value = !!health.ok
    bridgeOnline.value = !!health.bridge?.online
    bridgeAge.value = health.bridge?.age_sec ?? null
    const [ev, st, tools, dev, ph, ctl, ch] = await Promise.all([
      api('/api/events?limit=60'),
      api('/api/stats'),
      api('/api/tools'),
      api('/api/device'),
      api('/api/photos?limit=40'),
      api('/api/controls'),
      api('/api/chat?limit=80'),
    ])
    events.value = ev.events || []
    stats.value = st
    phrases.value = tools.phrases || []
    device.value = dev
    onPhotosUpdated(ph.photos || [])
    visionUrls.value = ph.vision_urls || dev.vision?.urls || []
    chat.value = ch.messages || []
    if (ctl.controls) controls.value = { ...controls.value, ...ctl.controls }
    if (ph.pending) pendingPhoto.value = ph.pending.active ? ph.pending : pendingPhoto.value
  } catch {
    apiOk.value = false
  } finally {
    checking.value = false
  }
}

function connectStream() {
  if (es) {
    es.close()
    es = null
  }
  if (reconnectTimer) {
    clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
  es = new EventSource('/api/events/stream')
  es.onopen = () => {
    streamOk.value = true
    apiOk.value = true
  }
  es.onmessage = (msg) => {
    streamOk.value = true
    try {
      const payload = JSON.parse(msg.data)
      if (payload.heartbeat) {
        apiOk.value = true
        bridgeOnline.value = !!payload.bridge?.online
        bridgeAge.value = payload.bridge?.age_sec ?? null
        if (payload.pending_photo) {
          pendingPhoto.value = payload.pending_photo.active ? payload.pending_photo : null
        }
        if (payload.latest_photo && payload.latest_photo !== photos.value[0]?.id) {
          refreshAll().then(() => {
            tab.value = 'photos'
          })
        }
        if (payload.latest_chat && payload.latest_chat !== chat.value[0]?.id) {
          refreshAll().then(() => {
            if (tab.value === 'live') tab.value = 'chat'
          })
        }
        return
      }
      applySnapshot(payload)
    } catch {
      /* ignore */
    }
  }
  es.onerror = () => {
    streamOk.value = false
    if (es) {
      es.close()
      es = null
    }
    reconnectTimer = setTimeout(() => {
      connectStream()
      refreshAll()
    }, 1500)
  }
}

async function run(name, fn) {
  busy.value = name
  try {
    const data = await fn()
    lastResult.value = { name, at: new Date().toISOString(), data }
    await refreshAll()
  } catch (err) {
    lastResult.value = { name, at: new Date().toISOString(), data: { error: String(err.message || err) } }
  } finally {
    busy.value = ''
  }
}

function sourceClass(source) {
  if (source === 'mcp' || source === 'device') return 'text-live'
  if (source === 'ui') return 'text-signal'
  return 'text-fog'
}

function photoSrc(photo) {
  if (!photo?.url) return ''
  const stamp = encodeURIComponent(photo.ts || photo.id || '')
  return `${photo.url}?t=${stamp}`
}

async function askDevicePhoto() {
  busy.value = 'photo'
  try {
    const data = await api('/api/photos/ask', {
      method: 'POST',
      body: JSON.stringify({ question: 'Descreva o que voce ve' }),
    })
    pendingPhoto.value = data.pending
    lastSpeak.value = data.speak_pt || ''
    tab.value = 'photos'
    lastResult.value = { name: 'ask_photo', at: new Date().toISOString(), data }
    if (window.speechSynthesis && data.wake_then_speak) {
      window.speechSynthesis.cancel()
      data.wake_then_speak.forEach((text, i) => {
        const u = new SpeechSynthesisUtterance(text)
        u.lang = 'pt-BR'
        u.rate = 0.95
        setTimeout(() => window.speechSynthesis.speak(u), i * 1400)
      })
    }
  } catch (err) {
    lastResult.value = { name: 'ask_photo', at: new Date().toISOString(), data: { error: String(err.message || err) } }
  } finally {
    busy.value = ''
  }
}

async function onPhotoFile(ev) {
  const file = ev.target?.files?.[0]
  if (!file) return
  photoBusy.value = true
  try {
    const body = new FormData()
    body.append('file', file)
    body.append('question', 'upload manual pixel lab')
    const res = await fetch('/api/photos/upload', { method: 'POST', body })
    const data = await res.json()
    if (!res.ok) throw new Error(data.error || res.statusText)
    lastResult.value = { name: 'take_photo', at: new Date().toISOString(), data }
    tab.value = 'photos'
    await refreshAll()
  } catch (err) {
    lastResult.value = { name: 'take_photo', at: new Date().toISOString(), data: { error: String(err.message || err) } }
  } finally {
    photoBusy.value = false
    if (ev.target) ev.target.value = ''
  }
}

function applyControlsPayload(data) {
  const c = data.controls || data
  controls.value = {
    volume: c.volume ?? controls.value.volume,
    brightness: c.brightness ?? controls.value.brightness,
    conversation_mode: c.conversation_mode ?? controls.value.conversation_mode,
    conversation_active: !!c.conversation_active,
  }
  lastSpeak.value = c.speak_pt || ''
  lastResult.value = { name: 'controls', at: new Date().toISOString(), data: c }
  // Backend already speaks via Windows TTS; browser fallback if needed
  if (!c.dispatch?.spoken && c.wake_then_speak?.length && window.speechSynthesis) {
    window.speechSynthesis.cancel()
    c.wake_then_speak.forEach((text, i) => {
      const u = new SpeechSynthesisUtterance(text)
      u.lang = 'pt-BR'
      u.rate = 0.95
      setTimeout(() => window.speechSynthesis.speak(u), i * 1400)
    })
  }
}

async function controlVolume(delta) {
  busy.value = 'volume'
  try {
    const data = await api('/api/controls/volume', {
      method: 'POST',
      body: JSON.stringify({ delta }),
    })
    applyControlsPayload(data)
  } catch (err) {
    lastResult.value = { name: 'volume', at: new Date().toISOString(), data: { error: String(err.message || err) } }
  } finally {
    busy.value = ''
  }
}

async function controlBrightness(delta) {
  busy.value = 'brightness'
  try {
    const data = await api('/api/controls/brightness', {
      method: 'POST',
      body: JSON.stringify({ delta }),
    })
    applyControlsPayload(data)
  } catch (err) {
    lastResult.value = { name: 'brightness', at: new Date().toISOString(), data: { error: String(err.message || err) } }
  } finally {
    busy.value = ''
  }
}

async function setConversation(active, mode = 'realtime') {
  busy.value = 'conversation'
  try {
    const data = await api('/api/controls/conversation', {
      method: 'POST',
      body: JSON.stringify({ active, mode }),
    })
    applyControlsPayload(data)
  } catch (err) {
    lastResult.value = { name: 'conversation', at: new Date().toISOString(), data: { error: String(err.message || err) } }
  } finally {
    busy.value = ''
  }
}

async function setListenMode(mode) {
  await setConversation(true, mode)
}

function speakLastCommand() {
  const parts = lastSpeak.value ? ['Hi ESP', lastSpeak.value] : ['Hi ESP', 'Entra em modo conversacao']
  if (!window.speechSynthesis) return
  window.speechSynthesis.cancel()
  parts.forEach((text, i) => {
    const u = new SpeechSynthesisUtterance(text)
    u.lang = 'pt-BR'
    u.rate = 0.95
    setTimeout(() => window.speechSynthesis.speak(u), i * 1400)
  })
}

async function clearLab() {
  busy.value = 'clear'
  try {
    const data = await api('/api/clear', { method: 'POST' })
    events.value = []
    photos.value = []
    chat.value = []
    pendingPhoto.value = null
    stats.value = data.stats || { total: 0, errors: 0, avg_ms: 0, by_tool: {}, by_source: {} }
    lastResult.value = null
    lastSpeak.value = ''
  } catch (err) {
    lastResult.value = { name: 'clear', at: new Date().toISOString(), data: { error: String(err.message || err) } }
  } finally {
    busy.value = ''
  }
}

onMounted(() => {
  refreshAll()
  connectStream()
  clockTimer = setInterval(() => {
    clock.value = new Date()
  }, 1000)
  retryTimer = setInterval(() => {
    if (!apiOk.value || !bridgeOnline.value) refreshAll()
  }, 3000)
})

onUnmounted(() => {
  clearInterval(clockTimer)
  clearInterval(retryTimer)
  if (reconnectTimer) clearTimeout(reconnectTimer)
  if (es) es.close()
})
</script>

<template>
  <div class="noise" />
  <div class="relative z-10 mx-auto min-h-screen max-w-7xl px-5 py-8 md:px-8 md:py-10">
    <header class="mb-8 grid gap-5 lg:grid-cols-[1.3fr_1fr] lg:items-end">
      <div>
        <p class="mb-2 font-mono text-[11px] uppercase tracking-[0.28em] text-fog">xiaozhi · pixel lab v2</p>
        <h1 class="font-display text-5xl font-extrabold leading-[0.9] tracking-tight text-sand md:text-6xl">
          Ops
          <span class="text-signal"> Console</span>
        </h1>
        <p class="mt-4 max-w-xl text-sm leading-relaxed text-fog">
          Teste local + feed ao vivo das tools chamadas pelo aparelho via MCP.
          Se a origem for <span class="text-live">mcp</span>, a resposta também sai na voz do ESP.
        </p>
      </div>

      <div class="grid gap-3 sm:grid-cols-2">
        <div class="border border-line bg-panel/80 p-4">
          <div class="flex items-center gap-2">
            <span class="h-2.5 w-2.5 rounded-full" :class="apiOk ? 'bg-live shadow-[0_0_12px_#3dcf8a]' : 'bg-signal/70'" />
            <span class="text-[11px] uppercase tracking-[0.18em]">api {{ apiOk ? 'online' : 'offline' }}</span>
          </div>
          <p class="mt-2 text-[11px] text-fog">{{ clock.toLocaleString() }}</p>
        </div>
        <div class="border border-line bg-panel/80 p-4" :class="livePulse ? 'ring-1 ring-live/50' : ''">
          <div class="flex items-center gap-2">
            <span class="h-2.5 w-2.5 rounded-full" :class="bridgeOnline ? 'bg-live shadow-[0_0_12px_#3dcf8a]' : 'bg-signal/70'" />
            <span class="text-[11px] uppercase tracking-[0.18em]">mcp {{ bridgeOnline ? 'connected' : 'away' }}</span>
          </div>
          <p class="mt-2 text-[11px] text-fog">
            heartbeat {{ bridgeAge == null ? '—' : bridgeAge + 's' }}
          </p>
        </div>
      </div>
    </header>

    <div class="mb-6 flex flex-wrap gap-2">
      <button
        v-for="item in tabs"
        :key="item"
        type="button"
        class="border px-3 py-1.5 text-[11px] uppercase tracking-[0.18em] transition"
        :class="tab === item ? 'border-signal bg-signal text-ink' : 'border-line text-fog hover:border-sand hover:text-sand'"
        @click="tab = item"
      >
        {{ item }}
      </button>
      <button
        type="button"
        class="ml-auto border border-line px-3 py-1.5 text-[11px] uppercase tracking-[0.18em] text-fog hover:border-sand hover:text-sand"
        @click="refreshAll"
      >
        {{ checking ? '…' : 'refresh' }}
      </button>
      <button
        type="button"
        class="border border-signal/70 px-3 py-1.5 text-[11px] uppercase tracking-[0.18em] text-signal hover:bg-signal hover:text-ink disabled:opacity-50"
        :disabled="busy === 'clear'"
        @click="clearLab"
      >
        {{ busy === 'clear' ? '…' : 'limpar' }}
      </button>
    </div>

    <section class="mb-6 border border-line bg-panel/80 p-4">
      <div class="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 class="font-display text-xl font-bold">Controles do aparelho</h2>
          <p class="mt-1 text-[11px] text-fog">Ao apertar, ativa no ESP (voz no PC + bridge MCP se online)</p>
        </div>
        <p v-if="lastSpeak" class="max-w-md text-right text-[11px] text-live">
          {{ lastResult?.data?.activated ? 'ativado · ' : '' }}“{{ lastSpeak }}”
        </p>
      </div>
      <div class="grid gap-4 lg:grid-cols-3">
        <div class="border border-line bg-ink/40 p-3">
          <div class="flex items-center justify-between text-[11px] uppercase tracking-[0.16em]">
            <span class="text-fog">volume</span>
            <span class="text-sand">{{ controls.volume }}%</span>
          </div>
          <div class="mt-3 flex gap-2">
            <button
              type="button"
              class="flex-1 border border-line px-3 py-2 text-sm text-sand hover:border-signal disabled:opacity-50"
              :disabled="!!busy || controls.volume <= 0"
              @click="controlVolume(-10)"
            >
              −
            </button>
            <button
              type="button"
              class="flex-1 border border-line px-3 py-2 text-sm text-sand hover:border-signal disabled:opacity-50"
              :disabled="!!busy || controls.volume >= 100"
              @click="controlVolume(10)"
            >
              +
            </button>
          </div>
        </div>
        <div class="border border-line bg-ink/40 p-3">
          <div class="flex items-center justify-between text-[11px] uppercase tracking-[0.16em]">
            <span class="text-fog">brilho</span>
            <span class="text-sand">{{ controls.brightness }}%</span>
          </div>
          <div class="mt-3 flex gap-2">
            <button
              type="button"
              class="flex-1 border border-line px-3 py-2 text-sm text-sand hover:border-signal disabled:opacity-50"
              :disabled="!!busy || controls.brightness <= 0"
              @click="controlBrightness(-10)"
            >
              −
            </button>
            <button
              type="button"
              class="flex-1 border border-line px-3 py-2 text-sm text-sand hover:border-signal disabled:opacity-50"
              :disabled="!!busy || controls.brightness >= 100"
              @click="controlBrightness(10)"
            >
              +
            </button>
          </div>
        </div>
        <div class="border border-line bg-ink/40 p-3">
          <div class="flex items-center justify-between text-[11px] uppercase tracking-[0.16em]">
            <span class="text-fog">conversação</span>
            <span :class="controls.conversation_active ? 'text-live' : 'text-fog'">
              {{ controls.conversation_active ? controls.conversation_mode : 'off' }}
            </span>
          </div>
          <div class="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              class="flex-1 bg-signal px-3 py-2 text-[11px] uppercase tracking-[0.14em] text-ink disabled:opacity-50"
              :disabled="!!busy"
              @click="setConversation(true, 'realtime')"
            >
              {{ busy === 'conversation' ? '…' : 'modo conversação' }}
            </button>
            <button
              type="button"
              class="border border-line px-3 py-2 text-[11px] uppercase tracking-[0.14em] text-fog hover:border-sand disabled:opacity-50"
              :disabled="!!busy"
              @click="setConversation(false)"
            >
              sair
            </button>
          </div>
          <button
            type="button"
            class="mt-2 w-full border border-live px-3 py-2 text-[11px] uppercase tracking-[0.14em] text-live hover:bg-live hover:text-ink disabled:opacity-50"
            :disabled="!!busy"
            @click="askDevicePhoto"
          >
            {{ busy === 'photo' ? '…' : 'tirar foto' }}
          </button>
          <div class="mt-2 flex gap-1">
            <button
              v-for="mode in ['auto', 'manual', 'realtime']"
              :key="mode"
              type="button"
              class="flex-1 border px-2 py-1 text-[10px] uppercase tracking-[0.12em]"
              :class="controls.conversation_mode === mode && controls.conversation_active ? 'border-live text-live' : 'border-line text-fog'"
              :disabled="!!busy"
              @click="setListenMode(mode)"
            >
              {{ mode }}
            </button>
          </div>
        </div>
      </div>
      <div class="mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          class="border border-signal px-3 py-1.5 text-[11px] uppercase tracking-[0.16em] text-signal hover:bg-signal hover:text-ink disabled:opacity-50"
          :disabled="!lastSpeak"
          @click="speakLastCommand"
        >
          falar comando no PC
        </button>
        <p class="text-[11px] text-fog">Depois do clique, diga a frase no aparelho (ou use “falar comando” se o mic do ESP ouvir o PC).</p>
      </div>
    </section>

    <div v-if="stats" class="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
      <div class="border border-line bg-ink/40 p-3">
        <p class="text-[10px] uppercase tracking-[0.16em] text-fog">calls</p>
        <p class="mt-1 font-display text-2xl font-bold">{{ stats.total }}</p>
      </div>
      <div class="border border-line bg-ink/40 p-3">
        <p class="text-[10px] uppercase tracking-[0.16em] text-fog">errors</p>
        <p class="mt-1 font-display text-2xl font-bold text-signal">{{ stats.errors }}</p>
      </div>
      <div class="border border-line bg-ink/40 p-3">
        <p class="text-[10px] uppercase tracking-[0.16em] text-fog">avg ms</p>
        <p class="mt-1 font-display text-2xl font-bold">{{ stats.avg_ms }}</p>
      </div>
      <div class="border border-line bg-ink/40 p-3">
        <p class="text-[10px] uppercase tracking-[0.16em] text-fog">mcp / ui</p>
        <p class="mt-1 font-display text-2xl font-bold">
          <span class="text-live">{{ sourceMix.mcp || 0 }}</span>
          <span class="text-fog"> / </span>
          <span class="text-signal">{{ sourceMix.ui || 0 }}</span>
        </p>
      </div>
    </div>

    <section v-show="tab === 'live'" class="grid gap-5 lg:grid-cols-[1.2fr_0.8fr]">
      <div class="border border-line bg-panel/70">
        <div class="flex items-center justify-between border-b border-line px-4 py-3">
          <h2 class="font-display text-xl font-bold">Live feed</h2>
          <span class="text-[10px] uppercase tracking-[0.16em] text-fog">sse · 1s</span>
        </div>
        <div class="max-h-[28rem] space-y-2 overflow-y-auto p-3">
          <article
            v-for="ev in events"
            :key="ev.id"
            class="border border-line/80 bg-ink/35 px-3 py-2.5"
          >
            <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px]">
              <span class="font-medium text-sand">{{ ev.tool }}</span>
              <span :class="sourceClass(ev.source)">{{ ev.source }}</span>
              <span class="text-fog">{{ ev.ms }}ms</span>
              <span class="ml-auto text-fog/80">{{ ev.ts }}</span>
            </div>
            <img
              v-if="ev.tool === 'take_photo' && ev.result?.url"
              :src="ev.result.url"
              :alt="ev.result.question || 'foto'"
              class="mt-2 max-h-48 w-full object-contain bg-ink/60"
            />
            <pre class="mt-2 overflow-x-auto text-[11px] leading-relaxed text-live/85">{{ JSON.stringify(ev.error ? { error: ev.error } : ev.result, null, 2) }}</pre>
          </article>
          <p v-if="!events.length" class="p-4 text-sm text-fog">Sem eventos ainda. Rode uma tool aqui ou peça no aparelho.</p>
        </div>
      </div>

      <div class="space-y-4">
        <div class="border border-line bg-ink/50 p-4">
          <h3 class="font-display text-lg font-bold">Última resposta</h3>
          <p v-if="chat[0]" class="mt-3 text-sm leading-relaxed text-sand">
            <span class="text-[10px] uppercase tracking-[0.14em]" :class="chat[0].role === 'assistant' ? 'text-live' : 'text-signal'">
              {{ chat[0].role }}
            </span>
            <span class="mt-2 block">{{ chat[0].text }}</span>
          </p>
          <p v-else class="mt-3 text-xs text-fog">Ainda sem fala do aparelho. Rode o bridge WS para espelhar STT/TTS.</p>
        </div>
        <div class="border border-line bg-ink/50 p-4">
          <h3 class="font-display text-lg font-bold">Última foto</h3>
          <img
            v-if="latestPhoto"
            :src="photoSrc(latestPhoto)"
            :alt="latestPhoto.question || 'foto'"
            class="mt-3 max-h-56 w-full object-contain bg-ink/70"
          />
          <p v-else class="mt-3 text-xs text-fog">Nenhuma ainda. Peça no aparelho ou abra Photos.</p>
          <p v-if="latestPhoto" class="mt-2 text-[11px] text-fog">{{ latestPhoto.question || '—' }} · {{ latestPhoto.bytes }} B</p>
        </div>
        <div class="border border-line bg-ink/50 p-4">
          <h3 class="font-display text-lg font-bold">Por tool</h3>
          <ul class="mt-3 space-y-2">
            <li v-for="(count, name) in toolMix" :key="name" class="flex justify-between text-xs">
              <span class="text-fog">{{ name }}</span>
              <span class="text-sand">{{ count }}</span>
            </li>
            <li v-if="!Object.keys(toolMix).length" class="text-xs text-fog">—</li>
          </ul>
        </div>
        <div class="border border-line bg-ink/50 p-4">
          <h3 class="font-display text-lg font-bold">Último JSON</h3>
          <pre class="mt-3 overflow-x-auto whitespace-pre-wrap break-all text-[11px] leading-relaxed text-live/90">{{
            lastResult ? JSON.stringify(lastResult.data, null, 2) : '// execute uma tool'
          }}</pre>
        </div>
      </div>
    </section>

    <section v-show="tab === 'chat'" class="border border-line bg-panel/70">
      <div class="flex items-center justify-between border-b border-line px-4 py-3">
        <h2 class="font-display text-xl font-bold">Conversa do aparelho</h2>
        <span class="text-[10px] uppercase tracking-[0.16em] text-fog">stt · tts · vision</span>
      </div>
      <div class="max-h-[32rem] space-y-3 overflow-y-auto p-4">
        <article
          v-for="msg in chatChrono"
          :key="msg.id"
          class="border px-3 py-2.5"
          :class="msg.role === 'assistant' ? 'border-live/40 bg-live/5' : 'border-signal/40 bg-signal/5'"
        >
          <div class="flex items-center gap-2 text-[10px] uppercase tracking-[0.14em]">
            <span :class="msg.role === 'assistant' ? 'text-live' : 'text-signal'">{{ msg.role }}</span>
            <span class="text-fog">{{ msg.kind }}</span>
            <span v-if="msg.emotion" class="text-fog">{{ msg.emotion }}</span>
            <span class="ml-auto text-fog/70">{{ msg.ts }}</span>
          </div>
          <p class="mt-2 text-sm leading-relaxed text-sand">{{ msg.text }}</p>
        </article>
        <p v-if="!chat.length" class="text-sm text-fog">
          Sem mensagens ainda. Com o bridge em <code class="text-signal">ws://LAN:8765</code> e o ESP apontando para ele,
          o que você fala e o que o aparelho responde aparecem aqui ao vivo.
        </p>
      </div>
    </section>

    <section v-show="tab === 'photos'" class="space-y-5">
      <div
        v-if="pendingPhoto?.active"
        class="border border-live/60 bg-live/10 px-4 py-3 text-sm text-live"
      >
        Aguardando foto do aparelho… “{{ pendingPhoto.question }}”
      </div>
      <div class="grid gap-4 lg:grid-cols-[1.1fr_0.9fr]">
        <div class="border border-line bg-panel/70 p-5">
          <h2 class="font-display text-xl font-bold">Camera → Pixel Lab</h2>
          <p class="mt-2 text-sm text-fog">
            Ao pedir foto, o JPEG precisa chegar em
            <code class="text-live">/mcp/vision/explain</code> — aí a galeria abre sozinha.
          </p>
          <ol class="mt-4 list-decimal space-y-2 pl-5 text-sm text-sand">
            <li>Acorde com <code class="text-signal">Hi ESP</code> ou 1× BOOT.</li>
            <li>Clique <span class="text-signal">pedir foto agora</span> (ou peça no ESP).</li>
            <li>O lab já força WS em <code class="text-signal">:8787/xiaozhi/v1/</code> e vision LAN.</li>
          </ol>
          <ul class="mt-4 space-y-1 text-[11px] text-fog">
            <li v-for="url in visionUrls" :key="url" class="break-all">· {{ url }}</li>
          </ul>
          <div class="mt-5 flex flex-wrap gap-2">
            <button
              type="button"
              class="bg-signal px-4 py-2.5 text-xs uppercase tracking-[0.18em] text-ink disabled:opacity-50"
              :disabled="!!busy"
              @click="askDevicePhoto"
            >
              {{ busy === 'photo' ? '…' : 'pedir foto agora' }}
            </button>
            <label class="inline-flex cursor-pointer border border-signal px-4 py-2.5 text-xs uppercase tracking-[0.18em] text-signal hover:bg-signal hover:text-ink">
              {{ photoBusy ? '…' : 'upload teste' }}
              <input class="hidden" type="file" accept="image/*" :disabled="photoBusy" @change="onPhotoFile" />
            </label>
          </div>
        </div>
        <div class="border border-line bg-ink/50 p-4" :class="photoFlash ? 'ring-2 ring-live' : ''">
          <h3 class="font-display text-lg font-bold">Preview</h3>
          <img
            v-if="latestPhoto"
            :src="photoSrc(latestPhoto)"
            class="mt-3 max-h-72 w-full object-contain bg-ink"
            :alt="latestPhoto.question || 'foto'"
          />
          <p v-else class="mt-3 text-sm text-fog">
            {{ pendingPhoto?.active ? 'Esperando o JPEG do ESP…' : 'Aguardando captura do dispositivo…' }}
          </p>
        </div>
      </div>
      <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <article v-for="photo in photos" :key="photo.id" class="border border-line bg-panel/70 overflow-hidden">
          <img :src="photoSrc(photo)" :alt="photo.question || 'foto'" class="h-44 w-full object-cover bg-ink" />
          <div class="space-y-1 px-3 py-2 text-[11px]">
            <p class="truncate text-sand">{{ photo.question || 'sem pergunta' }}</p>
            <p class="text-fog">{{ photo.source }} · {{ photo.bytes }} B</p>
            <p class="truncate text-fog/80">{{ photo.ts }}</p>
          </div>
        </article>
      </div>
      <p v-if="!photos.length" class="text-sm text-fog">Galeria vazia.</p>
    </section>

    <section v-show="tab === 'device'" class="space-y-5">
      <div v-if="!device" class="border border-line bg-panel/70 p-5 text-sm text-fog">Carregando perfil do dispositivo…</div>
      <template v-else>
        <div class="grid gap-4 lg:grid-cols-3">
          <div class="border border-line bg-panel/70 p-4 lg:col-span-1">
            <h2 class="font-display text-xl font-bold">Identidade</h2>
            <dl class="mt-3 space-y-2 text-xs">
              <div v-for="(val, key) in device.identity" :key="key" class="grid grid-cols-[7rem_1fr] gap-2">
                <dt class="uppercase tracking-[0.14em] text-fog">{{ key }}</dt>
                <dd class="break-all text-sand">{{ val }}</dd>
              </div>
            </dl>
          </div>
          <div class="border border-line bg-panel/70 p-4">
            <h2 class="font-display text-xl font-bold">Memória</h2>
            <div class="mt-3 grid grid-cols-2 gap-3">
              <div class="border border-line bg-ink/40 p-3">
                <p class="text-[10px] uppercase tracking-[0.14em] text-fog">SRAM</p>
                <p class="font-display text-2xl font-bold">{{ device.memory.sram_kb }} <span class="text-sm text-fog">KB</span></p>
              </div>
              <div class="border border-line bg-ink/40 p-3">
                <p class="text-[10px] uppercase tracking-[0.14em] text-fog">ROM</p>
                <p class="font-display text-2xl font-bold">{{ device.memory.rom_kb }} <span class="text-sm text-fog">KB</span></p>
              </div>
              <div class="border border-line bg-ink/40 p-3">
                <p class="text-[10px] uppercase tracking-[0.14em] text-fog">PSRAM</p>
                <p class="font-display text-2xl font-bold text-live">{{ device.memory.psram_mb }} <span class="text-sm text-fog">MB</span></p>
              </div>
              <div class="border border-line bg-ink/40 p-3">
                <p class="text-[10px] uppercase tracking-[0.14em] text-fog">Flash</p>
                <p class="font-display text-2xl font-bold text-signal">{{ device.memory.flash_mb }} <span class="text-sm text-fog">MB</span></p>
              </div>
            </div>
            <ul class="mt-3 space-y-1 text-[11px] text-fog">
              <li v-for="n in device.memory.notes" :key="n">· {{ n }}</li>
            </ul>
          </div>
          <div class="border border-line bg-panel/70 p-4">
            <h2 class="font-display text-xl font-bold">Rede atual</h2>
            <dl class="mt-3 space-y-2 text-xs">
              <div v-for="(val, key) in device.network" :key="key" class="grid grid-cols-[8rem_1fr] gap-2">
                <dt class="uppercase tracking-[0.14em] text-fog">{{ key }}</dt>
                <dd class="break-all text-sand">{{ val }}</dd>
              </div>
            </dl>
          </div>
        </div>

        <div class="border border-line bg-panel/70 p-5">
          <h2 class="font-display text-xl font-bold">Como entrar em listening</h2>
          <p class="mt-2 text-sm text-fog">
            Wake word: <span class="text-signal">{{ device.listening.wake_word }}</span>
            · alternativa: {{ device.listening.wake_alt }}
          </p>
          <ol class="mt-4 list-decimal space-y-2 pl-5 text-sm text-sand">
            <li v-for="step in device.listening.how_to_listen_now" :key="step">{{ step.replace(/^\d+\.\s*/, '') }}</li>
          </ol>
          <div class="mt-5 grid gap-3 md:grid-cols-3">
            <div v-for="mode in device.listening.modes" :key="mode.id" class="border border-line bg-ink/40 p-3">
              <p class="text-[11px] uppercase tracking-[0.16em] text-signal">{{ mode.name }}</p>
              <p class="mt-2 text-xs leading-relaxed text-fog">{{ mode.how }}</p>
            </div>
          </div>
          <ul class="mt-4 space-y-1 text-[11px] text-fog">
            <li v-for="tip in device.listening.tips" :key="tip">· {{ tip }}</li>
          </ul>
        </div>

        <div class="grid gap-4 lg:grid-cols-2">
          <div class="border border-line bg-panel/70 p-4">
            <h2 class="font-display text-xl font-bold">Botões</h2>
            <div class="mt-3 space-y-3 text-xs">
              <div class="border border-line bg-ink/35 p-3">
                <p class="text-signal">BOOT · GPIO {{ device.buttons.boot.gpio }}</p>
                <p class="mt-1 text-fog">1x {{ device.buttons.boot.click }}</p>
                <p class="text-fog">2x {{ device.buttons.boot.double_click }}</p>
                <p class="text-fog">long {{ device.buttons.boot.long_press }}</p>
              </div>
              <p class="text-fog">Vol+ GPIO {{ device.buttons.volume_up.gpio }} · Vol− GPIO {{ device.buttons.volume_down.gpio }} · PWR {{ device.buttons.power.action }}</p>
            </div>
          </div>
          <div class="border border-line bg-panel/70 p-4">
            <h2 class="font-display text-xl font-bold">Áudio / display / câmera</h2>
            <p class="mt-2 text-xs text-fog">
              {{ device.audio.codec_out }} + {{ device.audio.codec_in_array }} · {{ device.audio.sample_rate_in_hz }} Hz · {{ device.display.resolution_landscape }} · DVP {{ device.camera.compatible.join(', ') }}
            </p>
            <pre class="mt-3 overflow-x-auto text-[11px] leading-relaxed text-live/85">{{ JSON.stringify({ audio_i2s: device.audio.i2s, camera_pins: device.camera.pins, power: device.power }, null, 2) }}</pre>
          </div>
        </div>

        <div class="border border-line bg-panel/70 p-4">
          <h2 class="font-display text-xl font-bold">Componentes onboard</h2>
          <div class="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            <div
              v-for="c in device.onboard_components"
              :key="c.id"
              class="border border-line bg-ink/35 px-3 py-2 text-xs"
            >
              <span class="text-fog">{{ String(c.id).padStart(2, '0') }}</span>
              <span class="ml-2 text-sand">{{ c.name }}</span>
            </div>
          </div>
        </div>
      </template>
    </section>

    <section v-show="tab === 'tools'" class="grid gap-4 md:grid-cols-2">
      <form class="border border-line bg-panel/70 p-5" @submit.prevent="run('ping', () => api('/api/ping'))">
        <h3 class="font-display text-lg font-bold">ping</h3>
        <p class="mt-1 text-xs text-fog">Health check UI → API → log</p>
        <button class="mt-5 w-full bg-signal px-4 py-2.5 text-xs uppercase tracking-[0.18em] text-ink disabled:opacity-50" type="submit" :disabled="!!busy">
          {{ busy === 'ping' ? '…' : 'executar' }}
        </button>
      </form>

      <form
        class="border border-line bg-panel/70 p-5"
        @submit.prevent="run('echo', () => api('/api/echo', { method: 'POST', body: JSON.stringify({ text: echoText }) }))"
      >
        <h3 class="font-display text-lg font-bold">echo</h3>
        <input v-model="echoText" class="mt-4 w-full border border-line bg-ink/40 px-3 py-2 text-sm outline-none focus:border-signal" type="text" />
        <button class="mt-4 w-full border border-signal px-4 py-2.5 text-xs uppercase tracking-[0.18em] text-signal hover:bg-signal hover:text-ink disabled:opacity-50" type="submit" :disabled="!!busy">
          {{ busy === 'echo' ? '…' : 'executar' }}
        </button>
      </form>

      <form class="border border-line bg-panel/70 p-5" @submit.prevent="run('get_time', () => api('/api/time'))">
        <h3 class="font-display text-lg font-bold">get_time</h3>
        <button class="mt-5 w-full bg-signal px-4 py-2.5 text-xs uppercase tracking-[0.18em] text-ink disabled:opacity-50" type="submit" :disabled="!!busy">
          {{ busy === 'get_time' ? '…' : 'executar' }}
        </button>
      </form>

      <form
        class="border border-line bg-panel/70 p-5"
        @submit.prevent="run('add_numbers', () => api('/api/add', { method: 'POST', body: JSON.stringify({ a: Number(addA), b: Number(addB) }) }))"
      >
        <h3 class="font-display text-lg font-bold">add_numbers</h3>
        <div class="mt-4 grid grid-cols-2 gap-3">
          <input v-model.number="addA" class="border border-line bg-ink/40 px-3 py-2 text-sm outline-none focus:border-signal" type="number" />
          <input v-model.number="addB" class="border border-line bg-ink/40 px-3 py-2 text-sm outline-none focus:border-signal" type="number" />
        </div>
        <button class="mt-4 w-full border border-signal px-4 py-2.5 text-xs uppercase tracking-[0.18em] text-signal hover:bg-signal hover:text-ink disabled:opacity-50" type="submit" :disabled="!!busy">
          {{ busy === 'add_numbers' ? '…' : 'executar' }}
        </button>
      </form>

      <form class="border border-line bg-panel/70 p-5 md:col-span-2" @submit.prevent="run('system_info', () => api('/api/system'))">
        <h3 class="font-display text-lg font-bold">system_info</h3>
        <p class="mt-1 text-xs text-fog">Estado do bridge + paths internos</p>
        <button class="mt-4 w-full max-w-xs bg-signal px-4 py-2.5 text-xs uppercase tracking-[0.18em] text-ink disabled:opacity-50" type="submit" :disabled="!!busy">
          {{ busy === 'system_info' ? '…' : 'executar' }}
        </button>
      </form>
    </section>

    <section v-show="tab === 'phrases'" class="border border-line bg-panel/70 p-5">
      <h2 class="font-display text-xl font-bold">Fale no aparelho</h2>
      <p class="mt-2 max-w-2xl text-sm text-fog">
        Com <code class="text-signal">.\start.ps1</code> ligado e MCP Connected no console, diga estas frases.
        Os eventos aparecem no feed com origem <span class="text-live">mcp</span>.
      </p>
      <ul class="mt-5 space-y-2">
        <li
          v-for="phrase in phrases"
          :key="phrase"
          class="border border-line bg-ink/40 px-4 py-3 text-sm text-sand"
        >
          “{{ phrase }}”
        </li>
      </ul>
    </section>
  </div>
</template>
