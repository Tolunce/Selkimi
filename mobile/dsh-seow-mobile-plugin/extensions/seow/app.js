(function () {
  'use strict'

  var SERVICE = 'seow-mobile'
  var API = '/api/seow-mobile'
  var STAGE_NAMES = ['资料与检索', '实验与图表', '立项', '文献精读', '实验设计', '结果解读', '成稿', '复核', '归档']
  var POLL_ONLINE = 2500
  var POLL_OFFLINE = 4000

  function $(id) { return document.getElementById(id) }
  var els = {
    scroll: $('scroll'), connection: $('connection'), connectionText: $('connectionText'), deviceName: $('deviceName'),
    refreshBtn: $('refreshBtn'), offline: $('offline'), offlineTitle: $('offlineTitle'), offlineText: $('offlineText'),
    offlineDetail: $('offlineDetail'), retryBtn: $('retryBtn'), loading: $('loading'), dashboard: $('dashboard'),
    taskCount: $('taskCount'), taskStrip: $('taskStrip'), detail: $('detail'), composer: $('composer'),
    composerLabel: $('composerLabel'), modeHint: $('modeHint'), messageBox: $('messageBox'), sendBtn: $('sendBtn'),
    sendLabel: $('sendLabel'), quickPills: $('quickPills'), charCount: $('charCount'), stopBtn: $('stopBtn'),
    stopLabel: $('stopLabel'), receipt: $('receipt'), toast: $('toast'),
    newTaskBtn: $('newTaskBtn'), newTaskSheet: $('newTaskSheet'), newTaskClose: $('newTaskClose'), newTaskCancel: $('newTaskCancel'),
    newTaskWorkflow: $('newTaskWorkflow'), newTaskFlowDesc: $('newTaskFlowDesc'), newTaskText: $('newTaskText'),
    newTaskReceipt: $('newTaskReceipt'), newTaskCreate: $('newTaskCreate')
  }
  var state = {
    online: false, firstLoad: true, data: null, detail: null, selectedId: null, lastSync: 0, lastError: null,
    inFlight: false, sending: false, pending: null, receipt: null, confirmStopUntil: 0,
    tasksSig: '', detailSig: '', offlineSig: '', timer: 0, stopTimer: 0, toastTimer: 0,
    workflows: [], newSending: false, newPending: null, newReceipt: null
  }

  try {
    var saved = sessionStorage.getItem('seow.mobile.selected')
    if (saved) state.selectedId = saved
  } catch (e) {}

  function storeSelection(id) {
    try { if (id) sessionStorage.setItem('seow.mobile.selected', id) } catch (e) {}
  }
  function sleep(ms) { return new Promise(function (resolve) { setTimeout(resolve, ms) }) }
  function makeError(message, extra) {
    var error = new Error(message)
    if (extra) Object.keys(extra).forEach(function (key) { error[key] = extra[key] })
    return error
  }
  function esc(value) {
    return String(value == null ? '' : value).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;')
  }
  function pad(n) { return String(n).padStart(2, '0') }
  function fmtClock(ts, withDate) {
    if (!ts) return ''
    var d = new Date(Number(ts) * 1000)
    if (!isFinite(d.getTime())) return ''
    var now = new Date()
    var time = pad(d.getHours()) + ':' + pad(d.getMinutes())
    if (d.toDateString() === now.toDateString()) return time
    return (withDate === false ? time : (d.getMonth() + 1) + '/' + d.getDate() + ' ' + time)
  }
  function fmtDuration(seconds) {
    var s = Math.max(0, Number(seconds) || 0)
    if (s < 60) return Math.floor(s) + ' 秒'
    if (s < 3600) return Math.floor(s / 60) + ' 分 ' + Math.floor(s % 60) + ' 秒'
    return Math.floor(s / 3600) + ' 小时 ' + Math.floor((s % 3600) / 60) + ' 分'
  }
  function truncate(text, n) {
    var s = String(text || '')
    return s.length > n ? s.slice(0, n - 1) + '…' : s
  }
  function plainPreview(value) {
    return String(value || '').replace(/```[\s\S]*?```/g, ' ').replace(/!\[[^\]]*\]\([^)]*\)/g, ' ')
      .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').replace(/[*_`>#]+/g, '').replace(/\s+/g, ' ').trim()
  }
  function displayStatus(task) {
    if (!task) return '未知'
    if (task.running) return '进行中'
    if (task.research && task.stageRunStatus && task.stageRunStatus !== '进行中') return task.stageRunStatus
    return task.status || '未知'
  }
  function toneFor(status) {
    var s = String(status || '')
    if (/进行中|处理中|排队中|停止中/.test(s)) return 'live'
    if (/异常|需修改|失败|已中断|待审查|错误/.test(s)) return 'danger'
    if (/已完成|已复核|已通过|最新|已归档|本地/.test(s)) return 'ok'
    return 'idle'
  }
  function toast(message) {
    clearTimeout(state.toastTimer)
    els.toast.textContent = message
    els.toast.classList.add('show')
    state.toastTimer = setTimeout(function () { els.toast.classList.remove('show') }, 1800)
  }

  async function ensureBridge() {
    var waited = 0
    while (typeof window.__dshHostFetch !== 'function') {
      if (waited >= 3500) throw makeError('没有发现 AI-HUB 的扩展取数通道。请从手机 App 的扩展页打开 Seow。', { bridge: true, offline: true })
      await sleep(100)
      waited += 100
    }
  }
  function withTimeout(promise, ms) {
    return new Promise(function (resolve, reject) {
      var timer = setTimeout(function () { reject(makeError('电脑响应超时，可能正在恢复连接。', { offline: true })) }, ms)
      Promise.resolve(promise).then(function (value) { clearTimeout(timer); resolve(value) }, function (error) { clearTimeout(timer); reject(error) })
    })
  }
  async function request(path, options) {
    options = options || {}
    await ensureBridge()
    var init = { method: options.method || 'GET', cache: 'no-store' }
    if (options.body !== undefined) {
      init.headers = { 'Content-Type': 'application/json' }
      init.body = JSON.stringify(options.body)
    }
    var res
    try {
      res = await withTimeout(window.fetch(API + path, init), 10000)
    } catch (error) {
      if (error && error.offline) throw error
      throw makeError('手机到电脑的通道暂时不可用。', { offline: true, cause: error })
    }
    var text = ''
    try { text = await res.text() } catch (e) {}
    var data = null
    try { data = text ? JSON.parse(text) : null } catch (e) {}
    if (!data || typeof data !== 'object') {
      throw makeError('手机到电脑的通道没有返回有效数据。', { offline: !res.status || res.status >= 500 || res.status === 0, status: res.status })
    }
    if (!res.ok || data.ok === false) {
      var code = data.code || ''
      var offline = !res.status || res.status === 0 || res.status >= 500 || code === 'seow-offline' ||
        code === 'service-unavailable' || code === 'upstream-unreachable' || code === 'upstream-error'
      var message = data.message || data.error || (data.receipt && data.receipt.message) || '电脑没有完成这个请求。'
      var friendly = {
        'permission-denied': '当前手机配对没有执行指令的权限（需要 files.write）。请在这台电脑的 AI-HUB 移动端插件里核对设备权限。',
        'service-unknown': 'AI-HUB 还没加载 Seow 手机插件，请确认电脑上的插件已安装并启用。',
        'path-not-allowed': '手机扩展后台没有开放这个数据路径。',
        'seow-offline': '电脑上的 Seow 未运行，或桥接尚未启动。'
      }[code]
      throw makeError(friendly || message, { offline: offline, status: res.status || 0, code: code, data: data, receipt: data.receipt })
    }
    return data
  }

  function setReceipt(kind, title, detail) {
    state.receipt = { kind: kind, title: title, detail: detail || '' }
    renderReceipt()
  }
  function renderReceipt() {
    var r = state.receipt
    els.receipt.hidden = !r
    els.receipt.className = 'receipt' + (r ? ' ' + r.kind : '')
    if (!r) { els.receipt.innerHTML = ''; return }
    els.receipt.innerHTML = '<strong>' + esc(r.title) + '</strong>' + (r.detail ? '<small>' + esc(r.detail) + '</small>' : '')
  }

  function taskKind(t) {
    if (t.running) return '正在运行'
    if (t.research) return t.flowName || '科研工作站'
    return t.flowName || t.projectName || 'Seow 任务'
  }
  function renderTasks(tasks, focusSelected) {
    els.taskCount.textContent = tasks.length + ' 项'
    if (!tasks.length) {
      els.taskStrip.innerHTML = '<div class="empty">电脑上的 Seow 还没有任务。</div>'
      return
    }
    var previousLeft = els.taskStrip.scrollLeft
    els.taskStrip.innerHTML = tasks.map(function (t) {
      var selected = t.id === state.selectedId
      var status = displayStatus(t)
      var dot = t.running ? 'live' : (toneFor(status) === 'danger' ? 'danger' : (toneFor(status) === 'ok' ? 'ok' : ''))
      var sub = t.running && t.research && t.stageLabel ? (t.stageLabel + ' · 第 ' + (t.round || 1) + ' 轮') : status
      return '<button class="task-card" type="button" role="tab" aria-selected="' + (selected ? 'true' : 'false') +
        '" data-task="' + esc(t.id) + '">' +
        '<span class="kind">' + (t.running ? '<i class="dot live"></i>' : '') + esc(taskKind(t)) + '</span>' +
        '<strong>' + esc(t.title) + '</strong>' +
        '<span class="meta"><i class="dot ' + dot + '"></i>' + esc(sub) + '</span></button>'
    }).join('')
    if (focusSelected) {
      var active = els.taskStrip.querySelector('[aria-selected="true"]')
      if (active && active.scrollIntoView) active.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' })
      else els.taskStrip.scrollLeft = previousLeft
    } else {
      els.taskStrip.scrollLeft = previousLeft
    }
  }

  function renderSteps(t) {
    var steps = Array.isArray(t.steps) ? t.steps.slice(-8) : []
    if (!steps.length) return ''
    var rows = steps.map(function (s) {
      var cls = /已完成|完成|通过/.test(s.state) ? 'done' : (/进行中|处理中|running/.test(s.state) ? 'current' : (/异常|失败|需修改/.test(s.state) ? 'fail' : ''))
      var mark = cls === 'done' ? '✓' : (cls === 'fail' ? '!' : '')
      var meta = [s.who, s.effort, s.duration != null ? Number(s.duration).toFixed(1) + 's' : ''].filter(Boolean).join(' · ')
      return '<li class="' + cls + '"><span class="step-icon">' + mark + '</span><span class="step-body"><span class="step-title">' + esc(s.title) +
        '</span>' + (meta ? '<span class="step-meta">' + esc(meta) + '</span>' : '') + '</span></li>'
    }).join('')
    return '<section class="card"><div class="card-head"><h3>执行步骤</h3><span>' + steps.length + ' 步</span></div><ol class="steps">' + rows + '</ol></section>'
  }
  function renderActivity(t) {
    var events = Array.isArray(t.activity) ? t.activity.slice(-9).reverse() : []
    if (!events.length) return ''
    var rows = events.map(function (e) {
      var cls = e.status === 'error' ? 'error' : ((e.status === 'warn' || e.status === 'running') ? 'warn' : (e.tool ? '' : 'muted'))
      var detail = e.summary || (e.lines || []).join(' · ') || ''
      var title = e.title + (e.actor && e.actor !== '.' ? ' · ' + e.actor : '')
      return '<div class="event ' + cls + '"><span class="event-dot"></span><div class="event-body"><div class="event-line"><span class="event-title">' +
        esc(title) + '</span><span class="event-time">' + esc(fmtClock(e.at, false)) + '</span></div>' +
        (detail ? '<div class="event-detail">' + esc(detail) + '</div>' : '') + '</div></div>'
    }).join('')
    return '<section class="card"><div class="card-head"><h3>最近动态</h3><span>工具调用 · 运行记录</span></div><div class="timeline">' + rows + '</div></section>'
  }
  function renderMessages(t) {
    var messages = Array.isArray(t.messages) ? t.messages.slice(-7) : []
    if (!messages.length) return ''
    var rows = messages.map(function (m) {
      var me = !!m.isUser
      var who = me ? '我' : (m.who || 'Seow')
      var initial = me ? '我' : (who === 'DS' ? 'D' : (who === 'GPT' ? 'G' : (who === '龙妈' ? '龙' : (who === '肥鱼' ? '鱼' : who.slice(0, 1)))))
      var meta = [who, m.model, m.effort, m.node, m.delivery, fmtClock(m.at, false)].filter(Boolean).join(' · ')
      return '<div class="msg ' + (me ? 'me ' : '') + (m.partial ? 'streaming' : '') + '">' +
        '<div class="msg-avatar">' + esc(initial) + '</div><div class="msg-main"><div class="msg-meta"><span class="msg-who">' + esc(who) + '</span>' +
        (meta && !me ? esc(meta.replace(who + ' · ', '')) : (me ? '<span>' + esc(fmtClock(m.at, false)) + '</span>' : '')) + '</div>' +
        '<div class="msg-bubble">' + esc(m.text) + (m.truncated ? '<span class="msg-cut">手机端仅显示片段，完整内容在电脑上。</span>' : '') + '</div></div></div>'
    }).join('')
    return '<section class="card"><div class="card-head"><h3>最近对话</h3><span>最近 ' + messages.length + ' 条</span></div><div class="messages">' + rows + '</div></section>'
  }
  function renderDetail(t) {
    if (!t) { els.detail.innerHTML = '<div class="card"><div class="empty">选择电脑上的一项任务查看进度。</div></div>'; return }
    var status = displayStatus(t)
    var tone = toneFor(status)
    var research = t.research && t.stageIndex != null && t.stageTotal
    var html = '<section class="focus-card">'
    html += '<div class="focus-top"><p class="eyebrow">' + (t.running ? 'WORK IN PROGRESS' : 'TASK SNAPSHOT') + '</p>' +
      '<span class="status-pill ' + (tone === 'live' ? '' : tone) + '">' + (t.running ? '<i class="dot live"></i>' : '') + esc(status) + '</span></div>'
    html += '<h2>' + esc(t.title) + '</h2>'
    var headline = plainPreview(t.headline)
    if (headline) html += '<p class="headline">' + esc(headline) + '</p>'
    var contexts = []
    if (t.flowName) contexts.push(['工作流', t.flowName])
    if (t.projectName) contexts.push(['项目', t.projectName])
    if (t.longHorizon) contexts.push(['模式', '长程任务'])
    if (contexts.length) html += '<div class="context-line">' + contexts.map(function (x) { return '<span>' + esc(x[0] + ' · ' + x[1]) + '</span>' }).join('') + '</div>'
    if (research) {
      var doneCount = tone === 'ok' ? t.stageTotal : t.stageIndex
      var pct = Math.round(((doneCount + (t.running ? 1 : 0)) / t.stageTotal) * 100)
      if (pct > 100) pct = 100
      if (tone === 'ok') doneCount = t.stageTotal
      var rail = ''
      for (var i = 0; i < t.stageTotal; i++) {
        var cls = ''
        if (t.running) cls = i < t.stageIndex ? 'done' : (i === t.stageIndex ? 'current' : '')
        else cls = tone === 'ok' ? 'done' : (i < t.stageIndex ? 'done' : '')
        rail += '<i class="' + cls + '" title="' + esc(STAGE_NAMES[i] || '') + '"></i>'
      }
      html += '<div class="progress-wrap"><div class="progress-label"><strong>阶段 ' + (t.running ? (t.stageIndex + 1) : (tone === 'ok' ? t.stageTotal : Math.min(t.stageIndex + 1, t.stageTotal))) +
        ' / ' + t.stageTotal + ' · ' + esc(t.stageLabel || '归档') + '</strong><span>' + (tone === 'ok' ? '已完成' : (t.running ? '进行中 ' + pct + '%' : status)) + '</span></div>' +
        '<div class="rail" aria-label="科研阶段进度">' + rail + '</div><div class="stage-caption">资料与检索 → 实验与图表 → 立项 → 文献精读 → 实验设计 → 结果解读 → 成稿 → 复核 → 归档</div></div>'
    }
    var fourth = research ? (t.refs || 0) : (t.messageCount || 0)
    html += '<div class="stat-grid">' +
      '<div class="stat"><b>' + esc((t.round || 1) + (t.maxRounds ? ' / ' + t.maxRounds : '')) + '</b><small>协作轮次</small></div>' +
      '<div class="stat"><b>' + esc(t.toolCalls || 0) + '</b><small>工具调用</small></div>' +
      '<div class="stat"><b>' + esc(t.toolFailed || 0) + '</b><small>工具失败</small></div>' +
      '<div class="stat"><b>' + esc(fourth) + '</b><small>' + (research ? '登记文献' : '消息') + '</small></div></div>'
    if (t.longHorizon) {
      var lh = t.longHorizon
      var lhNames = { completed: '已完成', running: '进行中', paused: '等待输入', failed: '异常', stopped: '已停止' }
      var lhBits = ['轮次 ' + (lh.round || '–'), '产出 ' + (lh.outputs || 0), '台账 ' + (lh.ledgerEntries || 0), '上下文压缩 ' + (lh.compressionCycles || 0) + ' 次']
      html += '<div class="long-card"><b>长程任务 · ' + esc(lhNames[lh.status] || lh.outcome || lh.status || '进行中') + '</b><br>' + esc(lhBits.join(' · ')) +
        (lh.error ? '<br>' + esc(lh.error) : '') + '</div>'
    }
    if (t.error) html += '<div class="alert"><strong>需要处理：</strong>' + esc(t.error) + '</div>'
    if (research && t.research.issues && t.research.issues.length) html += '<div class="alert"><strong>复核待处理：</strong>' + esc(t.research.issues.join('；')) + '</div>'
    html += '</section>'
    html += renderSteps(t) + renderActivity(t) + renderMessages(t)
    els.detail.innerHTML = html
  }

  function autoGrow() {
    els.messageBox.style.height = 'auto'
    els.messageBox.style.height = Math.min(112, Math.max(38, els.messageBox.scrollHeight)) + 'px'
  }
  function syncComposer() {
    var d = state.detail
    var visible = !!(state.online && d)
    els.composer.hidden = !visible
    if (!visible) return
    els.composerLabel.textContent = '给「' + truncate(d.title, 18) + '」发指令'
    els.modeHint.textContent = d.running ? '运行中 · 会作为补充插话，下一步送达' : '空闲 · 发送后开启新一轮，可能消耗额度'
    els.modeHint.className = 'mode-hint' + (d.running ? ' live' : '')
    els.messageBox.disabled = state.sending
    var length = els.messageBox.value.length
    els.charCount.textContent = length + ' / 8000'
    els.charCount.className = 'char-count' + (length > 7600 ? ' near' : '')
    els.sendLabel.textContent = state.sending ? '发送中' : (d.running ? '插话' : '发送')
    els.sendBtn.disabled = state.sending || !state.online || !els.messageBox.value.trim()
    els.sendBtn.classList.toggle('is-sending', state.sending)
    var confirming = Date.now() < state.confirmStopUntil
    els.stopBtn.hidden = !d.running
    els.stopBtn.disabled = state.sending
    els.stopBtn.classList.toggle('confirm', confirming)
    els.stopLabel.textContent = confirming ? '确认停止？' : '停止任务'
    renderReceipt()
  }
  function render() {
    if (!state.online) {
      els.connection.className = 'connection ' + (state.firstLoad ? 'is-waiting' : 'is-offline')
      els.connectionText.textContent = state.firstLoad ? '正在寻找电脑上的 Seow…' : '电脑离线，无法连接'
      els.deviceName.textContent = ''
      els.loading.hidden = !state.firstLoad
      els.offline.hidden = state.firstLoad
      els.dashboard.hidden = true
      els.composer.hidden = true
      var error = state.lastError
      var isBridge = error && error.bridge
      els.offlineTitle.textContent = isBridge ? '请从手机 App 打开这个扩展。' : '电脑不在线，稍后再试。'
      els.offlineText.textContent = isBridge ? '当前页面没有拿到 AI-HUB 的取数通道。请确认手机连着那台电脑，然后从扩展页或右栏重新进入。' :
        '请确认电脑已开机、联网，并且 Seow 正在运行。手机不会在电脑离线时接收或排队任何指令。'
      els.offlineDetail.textContent = error && !isBridge ? (error.message || '') : ''
      return
    }
    els.loading.hidden = true
    els.offline.hidden = true
    els.dashboard.hidden = false
    els.connection.className = 'connection is-online'
    els.connectionText.textContent = '电脑在线 · ' + (Date.now() - state.lastSync < 5000 ? '刚刚同步' : fmtClock(state.lastSync / 1000, false) + ' 同步')
    var ext = window.__DSH_EXTENSION__ || {}
    var device = ext.device && ext.device.name ? ext.device.name : 'Seow 电脑'
    els.deviceName.textContent = '● ' + device
    var data = state.data || {}
    var tasks = Array.isArray(data.tasks) ? data.tasks : []
    state.workflows = Array.isArray(data.workflows) ? data.workflows : []
    state.detail = data.detail || null
    var tasksSig = JSON.stringify(tasks.map(function (t) { return [t.id, t.status, t.running, t.stageIndex, t.round, t.headline, t.title] }))
    if (tasksSig !== state.tasksSig) {
      var focus = state.focusSelected === true || !state.tasksSig
      state.focusSelected = false
      state.tasksSig = tasksSig
      renderTasks(tasks, focus)
    }
    var detailSig = JSON.stringify(data.detail)
    if (detailSig !== state.detailSig) {
      state.detailSig = detailSig
      renderDetail(data.detail)
    }
    syncComposer()
  }

  function renderNewReceipt() {
    var r = state.newReceipt
    els.newTaskReceipt.hidden = !r
    els.newTaskReceipt.className = 'receipt' + (r ? ' ' + r.kind : '')
    if (!r) { els.newTaskReceipt.innerHTML = ''; return }
    els.newTaskReceipt.innerHTML = '<strong>' + esc(r.title) + '</strong>' + (r.detail ? '<small>' + esc(r.detail) + '</small>' : '')
  }
  function syncNewTask() {
    var text = els.newTaskText.value.trim()
    els.newTaskCreate.disabled = state.newSending || !state.online || !text
    els.newTaskCreate.classList.toggle('is-sending', state.newSending)
    els.newTaskCreate.textContent = state.newSending ? '电脑创建中…' : '发送到电脑'
    renderNewReceipt()
  }
  function updateFlowDescription() {
    var selected = (state.workflows || []).find(function (w) { return w.id === els.newTaskWorkflow.value })
    if (!selected) { els.newTaskFlowDesc.textContent = '使用电脑当前默认工作流。'; return }
    var tags = []
    if (selected.isDefault) tags.push('电脑默认')
    if (selected.researchMode) tags.push('科研工作站')
    if (selected.longHorizon) tags.push('长程任务')
    els.newTaskFlowDesc.textContent = (tags.length ? '【' + tags.join(' · ') + '】' : '') + (selected.description || '已安装的 Seow 工作流。')
  }
  function openNewTask() {
    if (!state.online) return
    var flows = state.workflows || []
    els.newTaskWorkflow.innerHTML = flows.length ? flows.map(function (w) {
      return '<option value="' + esc(w.id) + '">' + esc(w.name) + '</option>'
    }).join('') : '<option value="">电脑默认工作流</option>'
    var preferred = flows.find(function (w) { return w.isDefault }) || flows[0]
    if (preferred) els.newTaskWorkflow.value = preferred.id
    if (state.newPending && flows.some(function (w) { return w.id === state.newPending.workflowId })) {
      els.newTaskWorkflow.value = state.newPending.workflowId
    }
    updateFlowDescription()
    if (!state.newPending) {
      els.newTaskText.value = ''
      state.newReceipt = null
    }
    els.newTaskSheet.hidden = false
    syncNewTask()
    setTimeout(function () { if (!els.newTaskSheet.hidden) els.newTaskText.focus() }, 120)
  }
  function closeNewTask() {
    if (state.newSending) return
    els.newTaskSheet.hidden = true
  }
  async function createNewTask() {
    var text = els.newTaskText.value.trim()
    if (!text || !state.online || state.newSending) return
    var workflowId = els.newTaskWorkflow.value || ''
    var command = state.newPending
    if (!command || command.text !== text || command.workflowId !== workflowId) {
      command = { command_id: newCommandId(), text: text, workflowId: workflowId }
      state.newPending = command
    }
    state.newSending = true
    state.newReceipt = null
    syncNewTask()
    try {
      var result = await request('/v1/tasks', { method: 'POST', body: {
        command_id: command.command_id, text: text, workflow_id: workflowId
      } })
      var receipt = result.receipt || {}
      if (!receipt.taskId) throw makeError('电脑没有返回新任务编号。')
      state.newPending = null
      state.selectedId = receipt.taskId
      storeSelection(receipt.taskId)
      state.receipt = null
      state.tasksSig = ''; state.detailSig = ''
      state.inFlight = false
      await refresh(false)
      state.newSending = false
      els.newTaskSheet.hidden = true
      toast(result.duplicate ? '任务已经创建，无需重复发送' : '已在电脑上创建并发送新任务')
    } catch (error) {
      state.newSending = false
      if (error && error.offline) {
        state.newPending = command
        state.newReceipt = { kind: 'pending', title: '网络中断，新任务回执尚未确认。', detail: '已保留同一回执编号；电脑上线后再次点发送不会重复建群。' }
        goOffline(error)
      } else {
        state.newPending = null
        state.newReceipt = { kind: 'error', title: '电脑没有创建这个任务。', detail: error.message || '请稍后重试。' }
        syncNewTask()
      }
    }
  }

  function schedule(ms) {
    clearTimeout(state.timer)
    state.timer = setTimeout(function () { refresh(false) }, ms)
  }
  function goOffline(error) {
    if (!els.newTaskSheet.hidden) { state.newSending = false; els.newTaskSheet.hidden = true }
    state.online = false
    state.data = null
    state.detail = null
    state.lastError = error || makeError('电脑不在线。', { offline: true })
    state.tasksSig = ''
    state.detailSig = ''
    render()
  }
  async function refresh(manual) {
    if (state.inFlight) return
    state.inFlight = true
    if (manual) els.refreshBtn.classList.add('is-spinning')
    try {
      var query = state.selectedId ? '?task=' + encodeURIComponent(state.selectedId) : ''
      var data = await request('/v1/overview' + query)
      var changedTask = state.selectedId !== data.selectedId
      state.online = true
      state.firstLoad = false
      state.lastError = null
      state.data = data
      state.selectedId = data.selectedId || null
      storeSelection(state.selectedId)
      state.lastSync = Date.now()
      if (changedTask) { state.tasksSig = ''; state.detailSig = '' }
      render()
      if (manual) toast('进度已刷新')
    } catch (error) {
      if (error && error.offline) {
        state.firstLoad = false
        goOffline(error)
      } else {
        // A valid reply with an application error still means the transport is up.
        if (state.online) {
          state.lastError = error
          render()
        } else {
          state.firstLoad = false
          goOffline(error)
        }
      }
    } finally {
      state.inFlight = false
      els.refreshBtn.classList.remove('is-spinning')
      schedule(document.hidden ? 12000 : (state.online ? POLL_ONLINE : POLL_OFFLINE))
    }
  }

  function newCommandId() {
    if (window.crypto && typeof window.crypto.randomUUID === 'function') return window.crypto.randomUUID()
    var bytes = new Uint8Array(16)
    if (window.crypto && window.crypto.getRandomValues) window.crypto.getRandomValues(bytes)
    else for (var i = 0; i < 16; i++) bytes[i] = Math.floor(Math.random() * 256)
    return 'm-' + Array.from(bytes).map(function (b) { return b.toString(16).padStart(2, '0') }).join('')
  }
  function shortCommand(id) { return String(id || '').replace(/-/g, '').slice(0, 8) }
  async function sendMessage() {
    var text = els.messageBox.value.trim()
    var d = state.detail
    if (!text || !state.online || !d || state.sending) return
    var command = state.pending
    if (!command || command.taskId !== d.id || command.action !== 'message' || command.text !== text) {
      command = { command_id: newCommandId(), taskId: d.id, action: 'message', text: text }
      state.pending = command
    }
    state.sending = true
    state.receipt = null
    syncComposer()
    try {
      var result = await request('/v1/tasks/' + encodeURIComponent(d.id) + '/command', {
        method: 'POST', body: { command_id: command.command_id, action: 'message', text: text }
      })
      var receipt = result.receipt || {}
      state.pending = null
      els.messageBox.value = ''
      autoGrow()
      state.sending = false
      setReceipt('ok', receipt.message || '电脑已接收。', (result.duplicate ? '重复请求已去重，不会重复执行。' : '') +
        '回执 ' + shortCommand(command.command_id) + ' · ' + fmtClock(Date.now() / 1000, false))
      toast(d.running ? '补充已送达电脑' : '新一轮指令已送达电脑')
      state.tasksSig = ''; state.detailSig = ''
      state.inFlight = false
      await refresh(false)
    } catch (error) {
      state.sending = false
      if (error && error.offline) {
        state.pending = command
        state.firstLoad = false
        state.receipt = { kind: 'pending', title: '网络中断，发送结果尚未确认。', detail: '同一回执编号已保留；重新连上后再点发送不会重复执行。' }
        goOffline(error)
      } else {
        state.pending = null
        state.receipt = { kind: 'error', title: '电脑没有接受这条指令。', detail: error.message || '请稍后重试。' }
        syncComposer()
      }
    }
  }
  async function sendStop() {
    var d = state.detail
    if (!d || !d.running || state.sending) return
    state.confirmStopUntil = 0
    clearTimeout(state.stopTimer)
    var commandId = newCommandId()
    state.sending = true
    state.receipt = null
    syncComposer()
    try {
      var result = await request('/v1/tasks/' + encodeURIComponent(d.id) + '/command', {
        method: 'POST', body: { command_id: commandId, action: 'stop' }
      })
      var receipt = result.receipt || {}
      state.sending = false
      setReceipt('ok', receipt.message || '已向电脑发送停止请求。', '回执 ' + shortCommand(commandId) + ' · ' + fmtClock(Date.now() / 1000, false))
      toast('已请求电脑停止任务')
      state.tasksSig = ''; state.detailSig = ''
      state.inFlight = false
      await refresh(false)
    } catch (error) {
      state.sending = false
      if (error && error.offline) {
        state.firstLoad = false
        state.receipt = { kind: 'pending', title: '停止请求的网络回执没有确认。', detail: '请重新连接后查看任务状态；若仍在运行，可以再次停止。' }
        goOffline(error)
      } else {
        state.receipt = { kind: 'error', title: '停止请求没有执行。', detail: error.message || '请稍后重试。' }
        syncComposer()
      }
    }
  }

  els.sendBtn.addEventListener('click', sendMessage)
  els.stopBtn.addEventListener('click', function () {
    if (!state.detail || !state.detail.running) return
    if (Date.now() < state.confirmStopUntil) return sendStop()
    state.confirmStopUntil = Date.now() + 4000
    syncComposer()
    clearTimeout(state.stopTimer)
    state.stopTimer = setTimeout(function () { state.confirmStopUntil = 0; syncComposer() }, 4200)
  })
  els.messageBox.addEventListener('input', function () { autoGrow(); syncComposer() })
  els.messageBox.addEventListener('keydown', function (event) {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); sendMessage() }
  })
  els.quickPills.addEventListener('click', function (event) {
    var button = event.target.closest('[data-fill]')
    if (!button) return
    els.messageBox.value = button.getAttribute('data-fill')
    autoGrow(); syncComposer(); els.messageBox.focus()
  })
  els.taskStrip.addEventListener('click', function (event) {
    var card = event.target.closest('[data-task]')
    if (!card) return
    var tid = card.getAttribute('data-task')
    if (!tid || tid === state.selectedId) return
    state.selectedId = tid
    storeSelection(tid)
    state.receipt = null
    state.detailSig = ''; state.tasksSig = ''
    state.focusSelected = true
    if (state.data) render()
    refresh(true)
  })
  els.refreshBtn.addEventListener('click', function () { refresh(true) })
  els.newTaskBtn.addEventListener('click', openNewTask)
  els.newTaskClose.addEventListener('click', closeNewTask)
  els.newTaskCancel.addEventListener('click', closeNewTask)
  els.newTaskSheet.addEventListener('click', function (event) { if (event.target === els.newTaskSheet) closeNewTask() })
  els.newTaskWorkflow.addEventListener('change', updateFlowDescription)
  els.newTaskText.addEventListener('input', syncNewTask)
  els.newTaskText.addEventListener('keydown', function (event) {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); createNewTask() }
  })
  els.newTaskCreate.addEventListener('click', createNewTask)
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && !els.newTaskSheet.hidden) closeNewTask()
  })
  els.retryBtn.addEventListener('click', function () {
    state.firstLoad = true
    state.lastError = null
    render()
    refresh(true)
  })
  document.addEventListener('visibilitychange', function () {
    if (!document.hidden) { clearTimeout(state.timer); refresh(false) }
  })
  window.addEventListener('error', function () {
    if (!state.firstLoad && state.online) return
    // Keep the page usable if an unexpected rendering error occurs.
    if (!state.lastError) state.lastError = makeError('页面显示遇到问题，请点刷新重试。', {})
  })

  autoGrow()
  var ext = window.__DSH_EXTENSION__ || {}
  if (ext.device && ext.device.name) els.deviceName.textContent = '● ' + ext.device.name
  render()
  refresh(false)
})()
