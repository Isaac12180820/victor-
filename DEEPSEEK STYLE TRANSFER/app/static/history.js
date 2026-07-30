const list = document.querySelector('#history-list');
const statusBox = document.querySelector('#history-status');
const detail = document.querySelector('#history-detail');
const rewriteTab = document.querySelector('#rewrite-history-tab');
const styleTab = document.querySelector('#style-history-tab');
let currentMode = 'zh';
let currentView = 'rewrites';

const copy = {
  zh: {
    pageTitle: '歷史記錄 · 文風映刻', brand: '文風映刻', back: '返回工作台', heading: '歷史記錄',
    intro: '成功任務會儲存在這台裝置上，並於 30 天後自動清理。', clearAll: '清空全部', detailHeading: '記錄詳情', close: '關閉',
    empty: '暫無歷史記錄。完成一次重寫後，結果會顯示在這裡。', version: '中文版', turbo: '⚡ 極速復現', fast_reproduce: '✍️ 快速復現', standard_reproduce: '📝 標準復現', standard_stealth: '🛡️ 標準隱身', strong_stealth: '💀 強效隱身', test_mode_1: '⚡ 快速隱身', test_mode_2: '💀 強力隱身', brute_force: '🔥 暴力模式', processing: '處理模式', temperature: '溫度', error: '錯誤', grammar: '語法', logic: '邏輯擬人', noun: '擬人名詞',
    view: '查看', remove: '刪除', removeConfirm: '確定刪除這筆記錄？', operationFailed: '操作失敗', noLogs: '這筆舊記錄沒有運作資訊。', retry: '重試', notEvaluated: '未評估', noRepetitions: '未發現明顯重複',
    author: '作者背景', unavailable: '未提供', source: '原文', reference: '參考文字', result: '重寫結果', quality: '品質評估', fact: '事實保留率', style: '文風相似度', genre: '體裁一致性', genreUnknown: '未辨識體裁', lengthRetention: '篇幅保留率', informationCompleteness: '資訊完整度', summaryWarning: '摘要化警告', warningYes: '有', warningNo: '無', distribution: '分布差異', templates: '模板句', aiPatterns: 'AI 模板特徵', noAiPatterns: '未發現所列 AI 模板特徵',
    styleAnalysis: '風格分析', profileEmpty: '未從參考文字中可靠辨識', parameters: '生成參數', output: '輸出語言', logs: 'AI 呼叫與運作資訊', clearConfirm: '確定清空全部文章記錄？此操作無法復原。', cleared: count => `已刪除 ${count} 筆文章記錄。`, rewriteTab: '文章紀錄', styleTab: '風格分析', styleEmpty: '暫無風格分析紀錄。完成一次風格分析後，檔案會顯示在這裡。', styleDetail: '風格檔案詳情', useCount: '使用次數', lastUsed: '最後使用', apply: '套用', styleRemoveConfirm: '確定刪除這個風格檔案？文章紀錄不會受到影響。', profileClearConfirm: '確定清空全部風格分析？文章紀錄不會受到影響。', profilesCleared: count => `已刪除 ${count} 個風格檔案。`,
    languages: {'zh-Hant': '繁體中文', 'zh-Hans': '簡體中文', 'en-GB': '英式英文', 'en-US': '美式英文'},
  },
  en: {
    pageTitle: 'History · Style Imprint', brand: 'Style Imprint', back: 'Back to workspace', heading: 'History',
    intro: 'Successful tasks are stored on this device and automatically deleted after 30 days.', clearAll: 'Clear all', detailHeading: 'Record details', close: 'Close',
    empty: 'No history yet. Completed rewrites will appear here.', version: 'English Version', turbo: '⚡ Turbo Reproduce', fast_reproduce: '✍️ Fast Reproduce', standard_reproduce: '📝 Standard Reproduce', standard_stealth: '🛡️ Standard Stealth', strong_stealth: '💀 Strong Stealth', test_mode_1: '⚡ Fast Stealth', test_mode_2: '💀 Power Stealth', brute_force: '🔥 Brute Force', processing: 'Processing mode', temperature: 'Temperature', error: 'Errors', grammar: 'Grammar', logic: 'Logic humanisation', noun: 'Noun humanisation',
    view: 'View', remove: 'Delete', removeConfirm: 'Delete this record?', operationFailed: 'Operation failed', noLogs: 'This older record has no operation information.', retry: 'Retry', notEvaluated: 'Not evaluated', noRepetitions: 'No obvious repetition found',
    author: 'Author context', unavailable: 'Not provided', source: 'Source article', reference: 'Style reference', result: 'Rewritten article', quality: 'Quality estimates', fact: 'Fact preservation', style: 'Style similarity', genre: 'Genre consistency', genreUnknown: 'Genre not identified', lengthRetention: 'Length retention', informationCompleteness: 'Information completeness', summaryWarning: 'Summary warning', warningYes: 'Warning', warningNo: 'Clear', distribution: 'Distribution difference', templates: 'Template sentences', aiPatterns: 'AI-pattern warnings', noAiPatterns: 'No listed AI pattern found',
    styleAnalysis: 'Style analysis', profileEmpty: 'Not reliably identified from the reference', parameters: 'Generation parameters', output: 'Output language', logs: 'AI calls and operation log', clearConfirm: 'Clear all rewrite records? This cannot be undone.', cleared: count => `Deleted ${count} rewrite record(s).`, rewriteTab: 'Rewrite records', styleTab: 'Style analyses', styleEmpty: 'No style analysis history yet. A profile will appear after style analysis completes.', styleDetail: 'Style profile details', useCount: 'Uses', lastUsed: 'Last used', apply: 'Use profile', styleRemoveConfirm: 'Delete this style profile? Rewrite records will not be affected.', profileClearConfirm: 'Clear all style analyses? Rewrite records will not be affected.', profilesCleared: count => `Deleted ${count} style profile(s).`,
    languages: {'zh-Hant': 'Traditional Chinese', 'zh-Hans': 'Simplified Chinese', 'en-GB': 'British English', 'en-US': 'American English'},
  },
};

const profileLabels = {
  zh: {language:'參考語言',sentence_length_distribution:'句長分布',sentence_length_pattern:'句長變化模式',paragraph_sentence_count_pattern:'每段句數',paragraph_length_variation:'段落長度變化',first_person_frequency:'第一人稱頻率',punctuation_habits:'慣用標點',discourse_particles_and_pauses:'語助詞與停頓',function_word_patterns:'功能詞／虛詞模式',common_words:'常用詞',avoided_words:'刻意避用詞',repetition_jump_supplement_habits:'重複、跳接與補充習慣',vocabulary_difficulty:'詞彙難度',word_preferences:'用詞偏好',tone:'語氣',rhythm:'節奏',connectors:'連接方式',rhetorical_devices:'修辭習慣'},
  en: {language:'Reference language',sentence_length_distribution:'Sentence-length distribution',sentence_length_pattern:'Sentence-length pattern',paragraph_sentence_count_pattern:'Sentences per paragraph',paragraph_length_variation:'Paragraph-length variation',first_person_frequency:'First-person frequency',punctuation_habits:'Punctuation habits',discourse_particles_and_pauses:'Discourse particles and pauses',function_word_patterns:'Function-word patterns',common_words:'Common words',avoided_words:'Deliberately avoided words',repetition_jump_supplement_habits:'Repetition, jumps and supplementary remarks',vocabulary_difficulty:'Vocabulary difficulty',word_preferences:'Word preferences',tone:'Tone',rhythm:'Rhythm',connectors:'Connectors',rhetorical_devices:'Rhetorical habits'},
};

const escapeHtml = value => {
  const node = document.createElement('div');
  node.textContent = value ?? '';
  return node.innerHTML;
};
const modeOf = item => (item?.workspace_mode || item?.parameters?.workspace_mode) === 'en' ? 'en' : 'zh';
const text = mode => copy[mode === 'en' ? 'en' : 'zh'];

function formatProfileValue(value, mode, empty) {
  if (value === null || value === undefined || value === '') return empty;
  if (Array.isArray(value)) return value.length ? value.map(item => formatProfileValue(item, mode, empty)).join(mode === 'en' ? ', ' : '、') : empty;
  if (typeof value === 'object') {
    const entries = Object.entries(value);
    return entries.length ? entries.map(([key, item]) => `${key}: ${formatProfileValue(item, mode, empty)}`).join(mode === 'en' ? '; ' : '；') : empty;
  }
  return String(value);
}

function renderProfileCards(profile, mode) {
  const labels = profileLabels[mode];
  const t = text(mode);
  const orderedKeys = Object.keys(labels);
  const extraKeys = Object.keys(profile || {}).filter(key => !orderedKeys.includes(key));
  const cards = [...orderedKeys, ...extraKeys].filter(key => Object.prototype.hasOwnProperty.call(profile || {}, key)).map(key => {
    const wide = ['sentence_length_distribution', 'repetition_jump_supplement_habits'].includes(key) ? ' wide' : '';
    return `<article class="profile-card${wide}"><span>${escapeHtml(labels[key] || key)}</span><p>${escapeHtml(formatProfileValue(profile[key], mode, t.profileEmpty))}</p></article>`;
  }).join('');
  return `<div class="profile-grid">${cards}</div>`;
}

function applyPageMode(mode) {
  currentMode = mode === 'en' ? 'en' : 'zh';
  const t = text(currentMode);
  document.documentElement.lang = currentMode === 'en' ? 'en-GB' : 'zh-Hant';
  document.title = t.pageTitle;
  document.querySelector('#brand-label').textContent = t.brand;
  document.querySelector('#back-link').textContent = t.back;
  document.querySelector('#history-heading').textContent = t.heading;
  document.querySelector('#history-intro').textContent = t.intro;
  document.querySelector('#delete-all').textContent = t.clearAll;
  rewriteTab.textContent = t.rewriteTab;
  styleTab.textContent = t.styleTab;
  document.querySelector('#detail-heading').textContent = t.detailHeading;
  document.querySelector('#close-detail').textContent = t.close;
}

async function request(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) {
    const message = typeof data.detail === 'object' ? data.detail.message : data.detail;
    throw new Error(message || text(currentMode).operationFailed);
  }
  return data;
}

function renderRewriteCard(item) {
  const mode = modeOf(item);
  const t = text(mode);
  const p = item.parameters;
  const date = new Date(item.created_at).toLocaleString(mode === 'en' ? 'en-GB' : 'zh-Hant');
  const processing = t[p.processing_mode] || t.standard_reproduce;
  return `<article class="history-card"><div><div class="history-meta"><span class="workspace-label">${t.version}</span>${escapeHtml(date)} · ${processing} · ${escapeHtml(t.languages[p.output_language] || p.output_language)} · ${t.temperature} ${p.temperature}% · ${t.error} ${p.error_injection}% · ${t.grammar} ${p.grammar_swapping}% · ${t.logic} ${p.logic_humanization}% · ${t.noun} ${p.noun_humanization}%</div><p class="history-preview">${escapeHtml(item.article_preview)}</p></div><div class="history-actions"><button class="quiet-button" data-view="${item.id}" data-mode="${mode}">${t.view}</button><button class="danger-button" data-delete="${item.id}" data-mode="${mode}">${t.remove}</button></div></article>`;
}

function renderStyleCard(item) {
  const mode = modeOf(item);
  const t = text(mode);
  const date = new Date(item.last_used_at).toLocaleString(mode === 'en' ? 'en-GB' : 'zh-Hant');
  return `<article class="history-card style-history-card"><div><div class="history-meta"><span class="workspace-label">${t.version}</span>${t.lastUsed}: ${escapeHtml(date)} · ${t.useCount}: ${item.use_count}</div><p class="history-preview">${escapeHtml(item.reference_preview)}</p></div><div class="history-actions"><button class="quiet-button" data-style-view="${item.id}" data-mode="${mode}">${t.view}</button><a class="apply-button" href="/?workspace_mode=${mode}&style_profile_id=${item.id}">${t.apply}</a><button class="danger-button" data-style-delete="${item.id}" data-mode="${mode}">${t.remove}</button></div></article>`;
}

async function loadHistory() {
  try {
    const items = await request(currentView === 'styles' ? '/api/style-profiles' : '/api/history');
    if (!items.length) {
      list.innerHTML = `<div class="empty">${currentView === 'styles' ? text(currentMode).styleEmpty : text(currentMode).empty}</div>`;
      return;
    }
    applyPageMode(modeOf(items[0]));
    list.innerHTML = items.map(currentView === 'styles' ? renderStyleCard : renderRewriteCard).join('');
  } catch (error) {
    statusBox.textContent = error.message;
    statusBox.className = 'status error';
  }
}

function renderStyleDetail(item) {
  const mode = modeOf(item);
  const t = text(mode);
  const lastUsed = new Date(item.last_used_at).toLocaleString(mode === 'en' ? 'en-GB' : 'zh-Hant');
  document.querySelector('#detail-heading').textContent = t.styleDetail;
  document.querySelector('#detail-content').innerHTML = `<div class="detail-block"><h3>${t.reference}</h3><p>${escapeHtml(item.style_reference_text)}</p></div><div class="detail-block"><h3>${t.styleAnalysis}</h3>${renderProfileCards(item.style_profile, mode)}</div><div class="detail-block"><h3>${t.lastUsed}</h3><p>${escapeHtml(lastUsed)} · ${t.useCount}: ${item.use_count}</p><a class="apply-button" href="/?workspace_mode=${mode}&style_profile_id=${item.id}">${t.apply}</a></div>`;
}

function renderDetail(item) {
  const mode = modeOf(item);
  const t = text(mode);
  const p = item.parameters;
  const logs = (item.operation_logs || []).map(log => `<li>${escapeHtml(new Date(log.timestamp).toLocaleTimeString(mode === 'en' ? 'en-GB' : 'zh-Hant'))} · ${escapeHtml(log.stage)} · ${escapeHtml(log.api_status)} · ${log.duration_ms} ms · ${t.retry} ${log.retry} · ${escapeHtml(log.message)}</li>`).join('') || `<li>${t.noLogs}</li>`;
  const metrics = item.quality_metrics || {};
  const score = value => value === null || value === undefined ? t.notEvaluated : `${value}%`;
  const repetitions = (metrics.repeated_sentence_pattern_warnings || []).join(' ') || t.noRepetitions;
  const aiPatterns = (metrics.ai_pattern_warnings || []).join(' ') || t.noAiPatterns;
  const genreDetail = metrics.source_genre && metrics.rewritten_genre ? `${metrics.source_genre} → ${metrics.rewritten_genre}` : t.genreUnknown;
  const processing = t[p.processing_mode] || t.standard_reproduce;
  document.querySelector('#detail-content').innerHTML = `<div class="detail-block"><h3>${t.author}</h3><p>${escapeHtml(item.author_context || t.unavailable)}</p></div><div class="detail-block"><h3>${t.source}</h3><p>${escapeHtml(item.article_to_rewrite)}</p></div><div class="detail-block"><h3>${t.reference}</h3><p>${escapeHtml(item.style_reference_text)}</p></div><div class="detail-block"><h3>${t.result}</h3><p>${escapeHtml(item.rewritten_article)}</p></div><div class="detail-block"><h3>${t.quality}</h3><p>${t.fact}: ${score(metrics.fact_preservation_rate)} · ${t.style}: ${score(metrics.style_similarity)} · ${t.genre}: ${score(metrics.genre_consistency)} (${escapeHtml(genreDetail)}) · ${t.lengthRetention}: ${score(metrics.length_retention_rate)} · ${t.informationCompleteness}: ${score(metrics.information_completeness)} · ${t.summaryWarning}: ${metrics.summary_compression_warning ? t.warningYes : t.warningNo} · ${t.distribution}: ${score(metrics.sentence_paragraph_distribution_difference)} · ${t.templates}: ${metrics.vague_assertion_template_sentence_count ?? t.notEvaluated}</p><p>${escapeHtml(repetitions)}</p><p>${t.aiPatterns}: ${escapeHtml(aiPatterns)}</p></div><div class="detail-block"><h3>${t.styleAnalysis}</h3>${renderProfileCards(item.style_profile, mode)}</div><div class="detail-block"><h3>${t.parameters}</h3><p class="detail-params">[${t.processing}: ${processing}] | [${t.output}: ${escapeHtml(t.languages[p.output_language] || p.output_language)}] | [${t.temperature}: ${p.temperature}%] | [${t.error}: ${p.error_injection}%] | [${t.grammar}: ${p.grammar_swapping}%] | [${t.logic}: ${p.logic_humanization}%] | [${t.noun}: ${p.noun_humanization}%]</p></div><div class="detail-block"><h3>${t.logs}</h3><ul>${logs}</ul></div>`;
}

list.addEventListener('click', async event => {
  const view = event.target.dataset.view;
  const remove = event.target.dataset.delete;
  const styleView = event.target.dataset.styleView;
  const styleRemove = event.target.dataset.styleDelete;
  const mode = event.target.dataset.mode === 'en' ? 'en' : 'zh';
  try {
    if (view) {
      const item = await request(`/api/history/${view}`);
      applyPageMode(modeOf(item));
      renderDetail(item);
      detail.hidden = false;
      detail.scrollIntoView({behavior: 'smooth'});
    }
    if (styleView) {
      const item = await request(`/api/style-profiles/${styleView}`);
      applyPageMode(modeOf(item));
      renderStyleDetail(item);
      detail.hidden = false;
      detail.scrollIntoView({behavior: 'smooth'});
    }
    if (remove && confirm(text(mode).removeConfirm)) {
      await request(`/api/history/${remove}`, {method: 'DELETE'});
      detail.hidden = true;
      applyPageMode(mode);
      await loadHistory();
    }
    if (styleRemove && confirm(text(mode).styleRemoveConfirm)) {
      await request(`/api/style-profiles/${styleRemove}`, {method: 'DELETE'});
      detail.hidden = true;
      applyPageMode(mode);
      await loadHistory();
    }
  } catch (error) {
    statusBox.textContent = error.message;
    statusBox.className = 'status error';
  }
});

document.querySelector('#close-detail').addEventListener('click', () => { detail.hidden = true; });
function setHistoryView(view) {
  currentView = view;
  const styles = view === 'styles';
  rewriteTab.classList.toggle('active', !styles);rewriteTab.setAttribute('aria-selected', String(!styles));
  styleTab.classList.toggle('active', styles);styleTab.setAttribute('aria-selected', String(styles));
  detail.hidden = true;statusBox.textContent = '';applyPageMode(currentMode);loadHistory();
}
rewriteTab.addEventListener('click', () => setHistoryView('rewrites'));
styleTab.addEventListener('click', () => setHistoryView('styles'));
document.querySelector('#delete-all').addEventListener('click', async () => {
  const t = text(currentMode);
  if (!confirm(currentView === 'styles' ? t.profileClearConfirm : t.clearConfirm)) return;
  try {
    const result = await request(currentView === 'styles' ? '/api/style-profiles' : '/api/history', {method: 'DELETE'});
    detail.hidden = true;
    statusBox.textContent = currentView === 'styles' ? t.profilesCleared(result.deleted) : t.cleared(result.deleted);
    await loadHistory();
  } catch (error) {
    statusBox.textContent = error.message;
    statusBox.className = 'status error';
  }
});

loadHistory();
