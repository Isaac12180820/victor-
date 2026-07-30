const form=document.querySelector('#rewrite-form');
const article=document.querySelector('#article');
const reference=document.querySelector('#reference');
const authorContext=document.querySelector('#author-context');
const statusBox=document.querySelector('#status');
const submitButton=document.querySelector('#submit-button');
const result=document.querySelector('#result');
const operationLog=document.querySelector('#operation-log');
const operationSummary=document.querySelector('#operation-summary');
const apiTestButton=document.querySelector('#api-test-button');
const zhipuTestButton=document.querySelector('#zhipu-test-button');
const siliconflowTestButton=document.querySelector('#siliconflow-test-button');
const volcengineTestButton=document.querySelector('#volcengine-test-button');
const generationWait=document.querySelector('#generation-wait');
const rewrittenArticle=document.querySelector('#rewritten-article');
let initialRewrittenArticle='';
let editRatioTimer;
const pairs=[['temperature','temperature-value'],['error','error-value'],['grammar','grammar-value'],['logic','logic-value'],['noun','noun-value']];
const languageLabels={'zh-Hant':'繁體中文','zh-Hans':'簡體中文','en-GB':'英式英文','en-US':'美式英文'};
const englishLanguageLabels={'zh-Hant':'Traditional Chinese','zh-Hans':'Simplified Chinese','en-GB':'British English','en-US':'American English'};
const versionButtons={zh:document.querySelector('#version-zh'),en:document.querySelector('#version-en')};
const outputLanguage=document.querySelector('#output-language');
const processingMode=document.querySelector('#processing-mode');
const styleProfileSelect=document.querySelector('#style-profile-select');
const refreshStyleProfiles=document.querySelector('#refresh-style-profiles');
const selectedOutput={zh:'zh-Hant',en:'en-GB'};
let workspaceMode='zh';
let selectedStyleProfileId=null;
let selectedStyleReference='';
let lastQualityMetrics=null;
let lastStyleProfile=null;
const ui={
  zh:{heroTitle:'讓文字保留資訊，<br><em>換一種熟悉的呼吸。</em>',heroBody:'從你擁有或已獲授權的中文參考文字中提取節奏、語氣與句式特徵，再完成一次有依據的中文重寫。',authorEyebrow:'AUTHOR CONTEXT · 選填',authorTitle:'補充你的作者背景',authorBody:'可寫下個人立場或實際經驗、自己真正會說的話、絕不會使用的詞，以及只有你知道的細節。未填寫也可正常生成。',anchor:'作者內容錨點',anchorPlaceholder:'例如：我親自參與過這個專案；我習慣說「先試試看」；不要使用「賦能」……',article:'待重寫文章',articlePlaceholder:'貼上需要保留核心資訊的原文；原文可以使用任何語言……',reference:'中文風格參考文字',referencePlaceholder:'只可貼上由你創作或已獲授權的中文風格樣本……',control:'生成控制',controlBody:'中文版只接受中文風格參考，並只輸出繁體中文或簡體中文。',output:'輸出語言',outputHelp:'中文版只輸出繁體中文或簡體中文。',outputs:[['zh-Hant','繁體中文'],['zh-Hans','簡體中文']],sliderNames:['溫度控制','錯誤注入','語法調換','邏輯擬人','擬人名詞'],sliderHelp:['控制表達變化；越高越有創意與隨機性。','加入少量錯別字或不自然近義詞。','借用與輸出中文不同的語法結構。','降低完整句子之間的連接詞；只有參考風格支持且語境自然時，中值短語最多出現兩次，高值可跨 2–3 段最多出現三次。','簡化生硬名詞；第一人稱只在原文、作者背景與參考風格均支持時使用。'],consent:'我確認中文風格參考文字由我創作，或我已取得相應使用授權。',risk:'已啟用人為錯誤或非母語語序，輸出可能降低可讀性，請務必複核。',submit:'分析風格並重寫',working:'正在分析、重寫並評估…',statusWorking:'任務通常包含三次模型呼叫；完整度不足時會額外重試一次。',result:'重寫後的文章',copy:'複製全文',copied:'已複製',editable:'可直接修改生成內容；人工修改比例會即時更新。',quality:'品質評估',qualityNote:'百分比為模型與本機規則的估算值，並非作者身分證明。',metricNames:['原文事實保留率','參考文風相似度','篇幅保留率','資訊完整度','摘要化警告','句長與段落分布差異','重複句型警告','空泛斷言及模板句','AI 模板特徵警告','使用者人工修改比例'],metricHelp:['依模式使用本機或模型評估','依模式使用本機或模型評估','同語言目標 85%–115%','依模式使用本機或模型評估','等待生成','越低越接近','等待生成','本機規則估算','等待生成','在此頁即時計算'],parameters:'生成參數',report:'風格一致性簡報',profile:'查看風格分析',console:'AI 呼叫與運作資訊',waiting:'AI 正在生成中，請耐心等待',logHeads:['時間','處理階段','API 狀態','耗時','重試','資訊'],logEmpty:'送出任務後，這裡會顯示安全的執行摘要。',footer:'本工具不承諾規避任何 AI 檢測；請對生成內容進行人工審閱。'},
  en:{heroTitle:'Keep the meaning.<br><em>Change the voice.</em>',heroBody:'Extract rhythm, tone and sentence patterns from an English reference you own or are authorised to use, then rewrite the article in natural English.',authorEyebrow:'AUTHOR CONTEXT · OPTIONAL',authorTitle:'Add your author context',authorBody:'Share your viewpoint, real experience, phrases you genuinely use, words you avoid, and details only you can provide. You may leave this blank.',anchor:'Author context',anchorPlaceholder:'Example: I worked on this project; I often say “let’s try it first”; never use the word “leverage”…',article:'Article to rewrite',articlePlaceholder:'Paste the source article. It may be written in any language…',reference:'English style reference',referencePlaceholder:'Only paste an English style sample that you wrote or are authorised to use…',control:'Generation controls',controlBody:'The English version only accepts an English style reference and only outputs British or American English.',output:'Output language',outputHelp:'Choose British or American English.',outputs:[['en-GB','British English'],['en-US','American English']],sliderNames:['Temperature','Error injection','Grammar swapping','Logic humanisation','Noun humanisation'],sliderHelp:['Controls variation and creativity.','Adds occasional typos or slightly awkward synonyms.','Borrows syntax from a language different from the English output.','Reduces formulaic reasoning and stock transitions; repetition is optional and only used when the reference style and context support it.','Simplifies technical wording; first person is used only when supported by the source, author context and reference style.'],consent:'I confirm that I wrote the English style reference or am authorised to use it.',risk:'Human-like errors or non-native syntax are enabled. Readability may be reduced; please review the result.',submit:'Analyse style and rewrite',working:'Analysing, rewriting and evaluating…',statusWorking:'This task normally makes three model calls; an extra retry is used only when completeness is too low.',result:'Rewritten article',copy:'Copy article',copied:'Copied',editable:'Edit the generated text directly; the human edit ratio updates automatically.',quality:'Quality estimates',qualityNote:'Percentages are model and local-rule estimates, not proof of authorship.',metricNames:['Fact preservation','Style similarity','Length retention','Information completeness','Summary warning','Sentence and paragraph distribution difference','Repeated-pattern warnings','Vague claims and template sentences','AI-pattern warnings','Human edit ratio'],metricHelp:['Local or model estimate, depending on mode','Local or model estimate, depending on mode','Same-language target: 85%–115%','Local or model estimate, depending on mode','Waiting for generation','Lower is closer','Waiting for generation','Local-rule estimate','Waiting for generation','Calculated live on this page'],parameters:'Generation parameters',report:'Style consistency report',profile:'View style analysis',console:'AI calls and operation log',waiting:'AI is generating. Please wait patiently.',logHeads:['Time','Stage','API status','Duration','Retry','Information'],logEmpty:'A safe execution summary will appear here after you submit a task.',footer:'This tool does not promise to bypass AI detectors. Please review all generated content.'}
};
ui.zh.statusWorking='標準模式會先修復違規段落，再以 70% 硬規則通過率驗收。';
ui.en.statusWorking='Standard mode repairs failing paragraphs first, then requires a 70% hard-rule pass rate.';
ui.zh.apiTest='測試 DeepSeek 連線';ui.zh.apiTesting='測試連線中…';ui.zh.apiKeyLabel='DeepSeek API Key';ui.zh.apiKeyApply='套用';ui.zh.apiKeyNote='金鑰僅儲存在此瀏覽器分頁中，關閉後即清除。';ui.zh.apiKeyPlaceholder='sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx';ui.zh.zhipuTest='測試 GLM 連線';ui.zh.zhipuTesting='測試 GLM 連線中…';ui.zh.siliconflowTest='測試 SiliconFlow 連線';ui.zh.siliconflowTesting='測試 SiliconFlow 連線中…';ui.zh.volcengineTest='測試豆包連線';ui.zh.volcengineTesting='測試豆包連線中…';
ui.en.apiTest='Test DeepSeek connection';ui.en.apiTesting='Testing connection…';ui.en.apiKeyLabel='DeepSeek API Key';ui.en.apiKeyApply='Apply';ui.en.apiKeyNote='Key is stored only in this browser tab and cleared when closed.';ui.en.apiKeyPlaceholder='sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx';ui.en.zhipuTest='Test GLM connection';ui.en.zhipuTesting='Testing GLM connection…';ui.en.siliconflowTest='Test SiliconFlow connection';ui.en.siliconflowTesting='Testing SiliconFlow connection…';ui.en.volcengineTest='Test Doubao connection';ui.en.volcengineTesting='Testing Doubao connection…';
const pageChrome={
  zh:{title:'文風映刻 · 文字風格遷移',brand:'文風映刻',brandAria:'文風映刻首頁',apiReady:'DeepSeek API 已設定',apiWaiting:'等待 API 設定',history:'歷史記錄',guide:'📖 使用說明',idle:'尚未開始'},
  en:{title:'Style Imprint · Text Style Transfer',brand:'Style Imprint',brandAria:'Style Imprint home',apiReady:'DeepSeek API configured',apiWaiting:'Waiting for API configuration',history:'History',guide:'📖 User Guide',idle:'Not started'}
};
const GUIDE={
  zh:`<p>歡迎使用 <strong>文風映刻</strong>——一款基於 DeepSeek 的文字風格遷移工具。它從你提供的參考文字中提取風格特徵（節奏、語氣、句式），然後將你的文章以該風格重新表達。</p>

<h3>🚀 快速入門</h3>
<ol>
  <li><strong>貼上文章</strong>——將需要重寫的文章貼入左側「<strong>待重寫文章</strong>」欄位。</li>
  <li><strong>提供風格參考</strong>——將你擁有授權的風格樣本貼入右側「<strong>風格參考文字</strong>」欄位。</li>
  <li><strong>選擇處理模式</strong>——從下拉選單中選擇適合的模式（見下方模式對照表）。</li>
  <li><strong>勾選授權確認</strong>——確認你擁有風格參考文字的使用授權。</li>
  <li><strong>點擊送出</strong>——按下「分析風格並重寫」按鈕，等待 AI 生成。</li>
</ol>

<h3>📋 處理模式對照表</h3>
<table class="mode-table">
  <thead><tr><th>模式</th><th>API 次數</th><th>預估時間</th><th>適合場景</th></tr></thead>
  <tbody>
    <tr><td>⚡ 極速復現</td><td>1–2</td><td>15–90 秒</td><td>快速草稿、風格測試、短篇文字</td></tr>
    <tr><td>✍️ 快速復現</td><td>1–3</td><td>30–120 秒</td><td>部落格、社群貼文、平衡速度與品質</td></tr>
    <tr><td>📝 標準復現</td><td>2–4</td><td>1–4 分鐘</td><td>長篇文章、高品質風格還原</td></tr>
    <tr><td>⚡ 快速隱身</td><td>4–6</td><td>5–7 分鐘</td><td>降低 AI 偵測、僅需 DeepSeek</td></tr>
    <tr><td>💀 強力隱身</td><td>10–12</td><td>7–9 分鐘</td><td>多模型指紋混合、三層隱身管線</td></tr>
    <tr><td>🔥 暴力模式</td><td>8–12</td><td>6–10 分鐘</td><td>跨語言翻譯鏈、三模型交叉改寫</td></tr>
  </tbody>
</table>
<div class="tip">模式名稱後方的數字為預估值，實際時間取決於文章長度、API 負載及是否觸發修復程序。</div>

<h3>🎛️ 生成控制參數</h3>
<p><strong>溫度控制 (0%–100%)</strong>——控制輸出的創意與隨機性。0% 為最保守、最一致；100% 為最富變化。</p>
<p><strong>錯誤注入 (0%–100%)</strong>——在輸出中加入少量錯別字或不自然近義詞，用於降低 AI 文字特徵。</p>
<p><strong>語法調換 (0%–100%)</strong>——借用非母語的語法結構，改變句子的組織方式。</p>
<p><strong>邏輯擬人 (0%–100%)</strong>——降低完整句子之間的連接詞，加入口語化的短語與跳接。</p>
<p><strong>擬人名詞 (0%–100%)</strong>——簡化生硬的技術名詞；第一人稱只在原文、作者背景與風格均支持時使用。</p>
<div class="tip">錯誤注入與語法調換是「風險參數」——只在非復現模式下顯示。啟用後可能降低可讀性，請務必人工複核。</div>

<h3>👤 作者內容錨點</h3>
<p>可選欄位。填寫你的個人立場、實際經驗、習慣用語、絕對不用的詞彙，以及只有你知道的細節。AI 會在重寫時參考這些資訊，讓輸出更貼近你的真實表達。</p>

<h3>📊 結果解讀</h3>
<p>生成完成後，頁面會顯示：</p>
<ul>
  <li><strong>重寫後的文章</strong>——可直接在頁面上編輯，人工修改比例會即時更新。</li>
  <li><strong>品質評估儀表板</strong>——11 項指標，包括事實保留率、文風相似度、篇幅保留率、AI 模板特徵等。</li>
  <li><strong>AI 審查面板</strong>——（隱身模式）列出建議手動修改的句子，點擊即可定位。</li>
  <li><strong>AI 呼叫記錄</strong>——展示每個 API 呼叫的階段、狀態、耗時和 token 用量。</li>
  <li><strong>風格一致性簡報</strong>——逐項對比參考風格與輸出風格的差異。</li>
</ul>

<h3>🔑 API 金鑰</h3>
<p>點擊頂欄的 API 狀態標籤即可設定 DeepSeek API Key。金鑰僅儲存在瀏覽器分頁中，關閉後即清除。強力隱身與暴力模式還需要 GLM（智譜）和豆包（火山引擎）的 API 設定——這些在伺服器端 <code>.env</code> 檔案中配置。</p>

<h3>📚 風格模範作家</h3>
<p>展開「風格模範」區域可瀏覽預設的作家風格卡片（張愛玲、沈從文、魯迅、龍應台、余秋雨、胡適、費孝通；英文版有 Nabokov、Hemingway、Austen、Didion、Wallace、Orwell、Russell）。選取作家後可直接套用其風格至參考文字。</p>

<h3>💡 使用技巧</h3>
<ul>
  <li><strong>風格參考品質最重要</strong>——參考文字的品質直接決定輸出品質。選擇最能代表你想要的風格的文字。</li>
  <li><strong>善用風格分析快取</strong>——相同參考文字會自動比對並跳過重複分析。</li>
  <li><strong>先快速後標準</strong>——先用極速或快速模式測試參考風格是否合適，確認後再改用標準模式。</li>
  <li><strong>人工審閱不可省略</strong>——所有 AI 生成內容都應經過人工核對，尤其是隱身模式的輸出。</li>
  <li><strong>長文分段處理</strong>——超過 3000 字的文章建議分段提交，品質會更穩定。</li>
</ul>

<hr>
<p style="color:var(--muted);font-size:12px">文風映刻不承諾規避任何 AI 檢測；請對生成內容進行人工審閱。</p>`,
  en:`<p>Welcome to <strong>Style Imprint</strong> — a DeepSeek-powered text style transfer tool. It extracts style features (rhythm, tone, sentence patterns) from your reference text and rewrites your article in that style.</p>

<h3>🚀 Quick Start</h3>
<ol>
  <li><strong>Paste your article</strong> — Paste the article you want to rewrite into the left "<strong>Article to rewrite</strong>" field.</li>
  <li><strong>Provide a style reference</strong> — Paste a style sample you own or are authorised to use into the right "<strong>Style reference</strong>" field.</li>
  <li><strong>Choose a processing mode</strong> — Select a mode from the dropdown (see comparison table below).</li>
  <li><strong>Confirm ownership</strong> — Tick the checkbox confirming you have the right to use the reference text.</li>
  <li><strong>Submit</strong> — Click "Analyse style and rewrite" and wait for the AI to generate.</li>
</ol>

<h3>📋 Processing Mode Comparison</h3>
<table class="mode-table">
  <thead><tr><th>Mode</th><th>API Calls</th><th>Est. Time</th><th>Best For</th></tr></thead>
  <tbody>
    <tr><td>⚡ Turbo Reproduce</td><td>1–2</td><td>15–90s</td><td>Quick drafts, style testing, short text</td></tr>
    <tr><td>✍️ Fast Reproduce</td><td>1–3</td><td>30–120s</td><td>Blog posts, social media, balanced speed</td></tr>
    <tr><td>📝 Standard Reproduce</td><td>2–4</td><td>1–4 min</td><td>Long articles, high-quality style transfer</td></tr>
    <tr><td>⚡ Fast Stealth</td><td>4–6</td><td>5–7 min</td><td>Reduce AI detection, DeepSeek only</td></tr>
    <tr><td>💀 Power Stealth</td><td>10–12</td><td>7–9 min</td><td>Multi-model fingerprint mixing, 3-layer stealth</td></tr>
    <tr><td>🔥 Brute Force</td><td>8–12</td><td>6–10 min</td><td>Cross-language translation chain, 3-model rewrite</td></tr>
  </tbody>
</table>
<div class="tip">Times are estimates. Actual duration depends on article length, API load, and whether repair passes are triggered.</div>

<h3>🎛️ Generation Controls</h3>
<p><strong>Temperature (0%–100%)</strong> — Controls output creativity and randomness. 0% = most conservative; 100% = most varied.</p>
<p><strong>Error Injection (0%–100%)</strong> — Adds occasional typos or unnatural synonyms to reduce AI-like patterns.</p>
<p><strong>Grammar Swapping (0%–100%)</strong> — Borrows syntax structures from a different language to vary sentence organisation.</p>
<p><strong>Logic Humanisation (0%–100%)</strong> — Reduces formulaic transitions; adds colloquial phrasing and natural jumps.</p>
<p><strong>Noun Humanisation (0%–100%)</strong> — Simplifies technical terms; first person only used when supported by source, author context, and style.</p>
<div class="tip">Error injection and grammar swapping are "risk parameters" — only visible in non-reproduce modes. They may reduce readability; always review the output.</div>

<h3>👤 Author Context</h3>
<p>Optional field. Share your viewpoint, real experience, phrases you genuinely use, words you avoid, and details only you know. The AI references this to make the output sound more like you.</p>

<h3>📊 Understanding Results</h3>
<p>Once generation completes, the page displays:</p>
<ul>
  <li><strong>Rewritten article</strong> — Editable directly on the page; human edit ratio updates in real time.</li>
  <li><strong>Quality dashboard</strong> — 11 metrics including fact preservation, style similarity, length retention, AI pattern warnings, etc.</li>
  <li><strong>AI Audit panel</strong> — (Stealth modes) Lists suggested manual edits; click to locate the sentence.</li>
  <li><strong>Operation log</strong> — Shows each API call's stage, status, duration and token usage.</li>
  <li><strong>Style consistency report</strong> — Item-by-item comparison of reference vs. output style.</li>
</ul>

<h3>🔑 API Key</h3>
<p>Click the API status badge in the top bar to set your DeepSeek API Key. The key is stored only in this browser tab and cleared when closed. Power Stealth and Brute Force modes also require GLM (Zhipu) and Doubao (Volcengine) API keys — these are configured server-side in the <code>.env</code> file.</p>

<h3>📚 Style Exemplars</h3>
<p>Expand the "Style Exemplars" section to browse preset writer style cards (Zhang Ailing, Shen Congwen, Lu Xun, Long Yingtai, Yu Qiuyu, Hu Shi, Fei Xiaotong; English: Nabokov, Hemingway, Austen, Didion, Wallace, Orwell, Russell). Select a writer to apply their style directly to the reference field.</p>

<h3>💡 Tips</h3>
<ul>
  <li><strong>Reference quality is key</strong> — The quality of your style reference directly determines output quality. Choose text that best represents your target style.</li>
  <li><strong>Use style caching</strong> — Identical reference text is automatically detected and skips repeated analysis.</li>
  <li><strong>Test fast first</strong> — Use Turbo or Fast mode to test whether a reference style works, then switch to Standard for the final run.</li>
  <li><strong>Always review</strong> — All AI-generated content should be reviewed by a human, especially stealth mode outputs.</li>
  <li><strong>Split long texts</strong> — For articles over 3,000 words, consider submitting in sections for more consistent quality.</li>
</ul>

<hr>
<p style="color:var(--muted);font-size:12px">Style Imprint does not promise to bypass AI detectors. Please review all generated content.</p>`
};const processingUi={
  zh:{label:'處理模式',help:'風格復現線（極速／快速／標準）：注重文筆與風格還原。隱身線（快速／強力／暴力）：快速隱身以 Humanizer-zh 改寫收尾（僅需 DeepSeek）；強力隱身先跑完整隱身管線，以 Humanizer-zh 改寫收尾，再針對性精修殘餘 AI 句型。',turbo:'⚡ 極速復現',fast_reproduce:'✍️ 快速復現',standard_reproduce:'📝 標準復現',test_mode_1:'⚡ 快速隱身',test_mode_2:'💀 強力隱身',brute_force:'🔥 暴力模式',turboStatus:'極速復現：快取命中時 1 次 API，未命中時 2 次。',fastStatus:'快速復現：本機品質評估，通常 1–2 次 API，嚴重問題才局部修復。',standardReproduceStatus:'標準復現：70% 門檻，本機先驗收，不確定時才追加模型評估。',testMode1Status:'快速隱身：風格分析 → 標準改寫 → Humanizer-zh 最終改寫（v4-pro）。僅需 DeepSeek 金鑰。4–6 次 API 呼叫，約 5–7 分鐘。',testMode2Status:'強力隱身：完整隱身管線（DS + GLM + 豆包）→ Humanizer-zh 最終改寫（v4-pro）→ 句子級 AI 模式掃描 → 針對性精修。三模型指紋混合，品質評估、規避、人味編輯、掃描、注入、破壞。10–12 次 API 呼叫，約 7–9 分鐘。',bruteForceStatus:'暴力模式：快速復現初稿 → 多語言翻譯鏈（中→英→日→中 或 英→日→中→英），三個模型家族（DS、GLM、Qwen）交叉改寫。實驗性模式，可能造成語意漂移，必須人工核對。',parameter:'處理模式',genre:'原文體裁一致性',genreHelp:'低溫模型評估',genreUnknown:'體裁未辨識'},
  en:{label:'Processing mode',help:'Reproduce line (Turbo/Fast/Standard): focus on style quality. Stealth line (Fast/Power/Brute): Fast Stealth applies Humanizer-zh rewrite (DeepSeek only); Power Stealth runs full stealth pipeline → Humanizer-zh → targeted polish for residual AI patterns.',turbo:'⚡ Turbo Reproduce',fast_reproduce:'✍️ Fast Reproduce',standard_reproduce:'📝 Standard Reproduce',test_mode_1:'⚡ Fast Stealth',test_mode_2:'💀 Power Stealth',brute_force:'🔥 Brute Force',turboStatus:'Turbo Reproduce: 1 API call with a cached style profile, otherwise 2.',fastStatus:'Fast Reproduce: local quality evaluation, normally 1–2 API calls; critical issues trigger repair.',standardReproduceStatus:'Standard Reproduce: 70% threshold, local validation first, model evaluation only when uncertain.',testMode1Status:'Fast Stealth: Style analysis → Standard rewrite → Humanizer-zh final rewrite (v4-pro). DeepSeek key only. 4–6 API calls, ~5–7 min.',testMode2Status:'Power Stealth: Full stealth pipeline (DS + GLM + Doubao) → Humanizer-zh final rewrite (v4-pro) → sentence-level AI pattern scan → targeted polish. Three-model fingerprint with evaluation, evasion, humanization, sweep, injection, disruption. 10–12 API calls, ~7–9 min.',bruteForceStatus:'Brute Force: fast reproduce draft → multi-language chain (ZH→EN→JA→ZH or EN→JA→ZH→EN). Three model families (DS, GLM, Qwen). Experimental — may cause semantic drift; human review required.',parameter:'Processing mode',genre:'Source genre consistency',genreHelp:'Low-temperature model estimate',genreUnknown:'Genre not identified'}
};
const auditTypeLabels={
  zh:{AI_TEMPLATE:'🤖 AI模板',LACKING_EXAMPLE:'📭 缺事例',NEEDS_IMPROVEMENT:'✏️ 建議改寫'},
  en:{AI_TEMPLATE:'🤖 AI Template',LACKING_EXAMPLE:'📭 Lacking Example',NEEDS_IMPROVEMENT:'✏️ Needs Improvement'}
};
const styleLibraryUi={
  zh:{title:'使用已保存的風格分析',help:'選取同版本的風格檔案即可跳過重複分析；快速模式也會自動比對完全相同的參考文字。',label:'風格分析紀錄',none:'不指定，依目前參考文字分析',refresh:'重新整理',empty:'目前沒有可重用的中文風格分析。',idle:'尚未選取已保存的風格分析。',loading:'正在載入風格分析紀錄…',selected:id=>`已選取風格檔案 #${id}，本次會跳過風格分析。`,failed:'無法載入風格分析紀錄。'},
  en:{title:'Use a saved style analysis',help:'Select a profile from this version to skip repeated analysis. Fast mode also matches identical reference text automatically.',label:'Style analysis history',none:'None — analyse the current reference',refresh:'Refresh',empty:'No reusable English style analyses yet.',idle:'No saved style analysis selected.',loading:'Loading style analysis history…',selected:id=>`Style profile #${id} selected. Style analysis will be skipped.`,failed:'Unable to load style analysis history.'}
};
const profileUi={
  zh:{empty:'未從參考文字中可靠辨識',fields:{language:'參考語言',sentence_length_distribution:'句長分布',sentence_length_pattern:'句長變化模式',paragraph_sentence_count_pattern:'每段句數',paragraph_length_variation:'段落長度變化',first_person_frequency:'第一人稱頻率',punctuation_habits:'慣用標點',discourse_particles_and_pauses:'語助詞與停頓',function_word_patterns:'功能詞／虛詞模式',common_words:'常用詞',avoided_words:'刻意避用詞',repetition_jump_supplement_habits:'重複、跳接與補充習慣',vocabulary_difficulty:'詞彙難度',word_preferences:'用詞偏好',tone:'語氣',rhythm:'節奏',connectors:'連接方式',rhetorical_devices:'修辭習慣'}},
  en:{empty:'Not reliably identified from the reference',fields:{language:'Reference language',sentence_length_distribution:'Sentence-length distribution',sentence_length_pattern:'Sentence-length pattern',paragraph_sentence_count_pattern:'Sentences per paragraph',paragraph_length_variation:'Paragraph-length variation',first_person_frequency:'First-person frequency',punctuation_habits:'Punctuation habits',discourse_particles_and_pauses:'Discourse particles and pauses',function_word_patterns:'Function-word patterns',common_words:'Common words',avoided_words:'Deliberately avoided words',repetition_jump_supplement_habits:'Repetition, jumps and supplementary remarks',vocabulary_difficulty:'Vocabulary difficulty',word_preferences:'Word preferences',tone:'Tone',rhythm:'Rhythm',connectors:'Connectors',rhetorical_devices:'Rhetorical habits'}}
};
const EXEMPLARS={
  zh:[
    {id:'zhangailing',name:'張愛玲',emoji:'🥀',tags:'精緻 · 蒼涼 · 都市感',
     text:`上海為了「節省天光」，將所有的時鐘都撥快了一小時，然而白公館裏說：「我們用的是老鐘。」他們的十點鐘是人家的十一點。他們唱歌唱走了板，跟不上生命的胡琴。胡琴咿咿呀呀拉着，在萬盞燈的夜晚，拉過來又拉過去，說不盡的蒼涼的故事——不問也罷！白流蘇，這時候，正對著鏡子，在那兒試她的旗袍。她這件旗袍，做得特別的長，直垂到腳踝上。她看著鏡子裏的自己，不由得自憐起來。她從前有過許多男人，可是他們都不過是到她這兒來混混，沒有一個真心待她的。她現在已經三十出頭了，往日的青春，早已成了過眼雲煙。她覺得自己像是站在一片廢墟上，四周都是斷壁殘垣，看不到一點希望。柳原在燈下看著她，說：\"你知道麼？你的特長是低頭。\"流蘇吃驚地抬起頭來。柳原道：\"有人善於說話，有人善於笑，有人善於管家，你是善於低頭的。\"流蘇道：\"我什麼都不會。我是頂無用的人。\"柳原笑道：\"無用的女人是最厲害的女人。\"她不懂這話是什麼意思，可是直覺地感到不是好話。她那時還年輕，不知道命運贈送的禮物，早已在暗中標好了價格。`},
    {id:'shencongwen',name:'沈從文',emoji:'🏞️',tags:'田園 · 樸實 · 湘西風土',
     text:`由四川過湖南去，靠東有一條官路。這官路將近湘西邊境到了一個地方名為「茶峒」的小山城時，有一小溪，溪邊有座白色小塔，塔下住了一戶單獨的人家。這人家只一個老人，一個女孩子，一隻黃狗。小溪流下去，繞山岨流去了約三里便匯入茶峒大河。人若過溪越小山走去，則只一里路就到了茶峒城邊。溪流如弓背，山路如弓弦，故遠近有了小小差異。小溪寬約廿丈，河床為大片石頭作成。靜靜的河水即或深到一篙不能落底，卻依然清澈透明，河中游魚來去皆可以計數。茶峒地方憑水依山築城，近山的一面，城牆如一條長蛇，緣山爬去。臨水一面則在城外河邊留出餘地設碼頭，灣泊小小篷船。船下行時運桐油青鹽，上行則運棉花棉紗以及布匹雜糧同海味。貫串各個碼頭有一條河街，人家房子多一半著陸，一半在水，因為餘地有限，那些房子莫不設有吊腳樓。`},
    {id:'luxun',name:'魯迅',emoji:'✒️',tags:'犀利 · 簡潔 · 諷喻',
     text:`我冒了嚴寒，回到相隔二千餘里，別了二十餘年的故鄉去。時候既然是深冬；漸近故鄉時，天氣又陰晦了，冷風吹進船艙中，嗚嗚的響，從篷隙向外一望，蒼黃的天底下，遠近橫着幾個蕭索的荒村，沒有一些活氣。我的心禁不住悲涼起來了。阿！這不是我二十年來時時記得的故鄉？我所記得的故鄉全不如此。我的故鄉好得多了。但要我記起他的美麗，說出他的佳處來，卻又沒有影像，沒有言辭了。彷彿也就如此。於是我自己解釋說：故鄉本也如此——雖然沒有進步，也未必有如我所感的悲涼，這只是我自己心情的改變罷了。因為我這次回鄉，本沒有什麼好心緒。我這次是專為了別他而來的。我們多年聚族而居的老屋，已經公同賣給別姓了，交屋的期限，只在本年。所以必須趕在正月初一以前，永別了熟識的老屋，而且遠離了熟識的故鄉，搬家到我在謀食的異地去。`},
    {id:'longyingtai',name:'龍應台',emoji:'🖋️',tags:'精準思辨 · 社會觀察 · 理性抒情',
     text:`我慢慢地、慢慢地了解到，所謂父女母子一場，只不過意味著，你和他的緣分就是今生今世不斷地在目送他的背影漸行漸遠。你站立在小路的這一端，看著他逐漸消失在小路轉彎的地方，而且，他用背影默默告訴你：不必追。我慢慢地、慢慢地意識到，我的落寞，彷彿和另一個背影有關。博士學位讀完之後，我回到台灣教書。到大學報到第一天，父親用他那輛運送飼料的廉價小貨車長途送我。到了我才發覺，他沒開到大學正門口，而是停在側門的窄巷邊。卸下行李之後，他爬回車內，準備回去，明明發動了引擎，卻又搖下車窗，頭伸出來說：「女兒，爸爸覺得很對不起你，這種車子實在不是送大學教授的車子。」`},
    {id:'yuqiuyu',name:'余秋雨',emoji:'📜',tags:'文化書寫 · 學者散文 · 歷史感懷',
     text:`這是一個巨大的民族悲劇。王道士只是這齣悲劇中錯步上前的小丑。一位年輕詩人寫道，那天傍晚，當冒險家斯坦因裝滿箱子的一隊牛車正要啟程，他回頭看了一眼西天淒艷的晚霞。那裡，一個古老民族的傷口在滴血。我一直在想，如果運送這批文物的車隊中有我們中國學者，場面會是什麼樣子？他們也許會據理力爭，也許會設法拖延，也許會以自己的學術聲望擔保——但歷史沒有也許。王道士從外國人手中接過極少的銀元，換取了一大箱一大箱的經卷、絹畫、織物。敦煌文物被運走的情形，經常讓我暗自流淚。`},
    {id:'hushih',name:'胡適',emoji:'🎓',tags:'清晰論證 · 科學方法 · 白話文範式',
     text:`我這幾年來做學問，只守著一句話：「大膽的假設，小心的求證。」假設不大膽，不能有所發明；求證不小心，不能有所樹立。我每立一說，總想處處顧到證據，總想時時修改我的假設。從不把假設當作結論。我很曉得：我是一個有歷史癖的人，所以事事處處，總想尋出一個歷史的變遷的線索來。我常說：做學問要在不疑處有疑，待人要在有疑處不疑。這兩句話，是我一生行事與治學的方針。凡是一個問題，我們如果肯下一番老老實實的工夫，總可以尋出一些條理來。`},
    {id:'feixiaotong',name:'費孝通',emoji:'🔬',tags:'社會學視野 · 概念界定 · 田野觀察',
     text:`中國社會是鄉土性的。我說中國社會的基層是鄉土性的，那是因為我考慮到從這基層上曾長出一層比較上和鄉土基層不完全相同的社會，而且在近百年來更在東西方接觸邊緣上發生了一種很特殊的社會。這些社會的特性我們暫時不提，將來再說。我們不妨先集中注意那些被稱為土頭土腦的鄉下人。他們才是中國社會的基層。我們說鄉下人土氣，雖則似乎帶著幾分藐視的意味，但這個土字卻用得很好。土字的基本意義是指泥土。鄉下人離不了泥土，因為在鄉下住，種地是最基本的謀生辦法。`},
  ],
  en:[
    {id:'nabokov',name:'Vladimir Nabokov',emoji:'🦋',tags:'Elaborate · Playful · Visual',
     text:`Lolita, light of my life, fire of my loins. My sin, my soul. Lo-lee-ta: the tip of the tongue taking a trip of three steps down the palate to tap, at three, on the teeth. Lo. Lee. Ta. She was Lo, plain Lo, in the morning, standing four feet ten in one sock. She was Lola in slacks. She was Dolly at school. She was Dolores on the dotted line. But in my arms she was always Lolita. Did she have a precursor? She did, indeed she did. In point of fact, there might have been no Lolita at all had I not loved, one summer, an initial girl-child. In a princedom by the sea. Oh when? About as many years before Lolita was born as my age was that summer. You can always count on a murderer for a fancy prose style. Ladies and gentlemen of the jury, exhibit number one is what the seraphs, the misinformed, simple, noble-winged seraphs, envied. Look at this tangle of thorns.`},
    {id:'hemingway',name:'Ernest Hemingway',emoji:'🎣',tags:'Sparse · Direct · Rhythmic',
     text:`He was an old man who fished alone in a skiff in the Gulf Stream and he had gone eighty-four days now without taking a fish. In the first forty days a boy had been with him. But after forty days without a fish the boy's parents had told him that the old man was now definitely and finally salao, which is the worst form of unlucky, and the boy had gone at their orders in another boat which caught three good fish the first week. It made the boy sad to see the old man come in each day with his skiff empty and he always went down to help him carry either the coiled lines or the gaff and harpoon and the sail that was furled around the mast. The sail was patched with flour sacks and, furled, it looked like the flag of permanent defeat. The old man was thin and gaunt with deep wrinkles in the back of his neck. The brown blotches of the benevolent skin cancer the sun brings from its reflection on the tropic sea were on his cheeks.`},
    {id:'austen',name:'Jane Austen',emoji:'👒',tags:'Witty · Refined · Ironic',
     text:`It is a truth universally acknowledged, that a single man in possession of a good fortune, must be in want of a wife. However little known the feelings or views of such a man may be on his first entering a neighbourhood, this truth is so well fixed in the minds of the surrounding families, that he is considered as the rightful property of some one or other of their daughters. "My dear Mr. Bennet," said his lady to him one day, "have you heard that Netherfield Park is let at last?" Mr. Bennet replied that he had not. "But it is," returned she; "for Mrs. Long has just been here, and she told me all about it." Mr. Bennet made no answer. "Do you not want to know who has taken it?" cried his wife impatiently. "You want to tell me, and I have no objection to hearing it." This was invitation enough. "Why, my dear, you must know, Mrs. Long says that Netherfield is taken by a young man of large fortune from the north of England."`},
    {id:'didion',name:'Joan Didion',emoji:'📰',tags:'Precise · Observational · Unflinching',
     text:`We tell ourselves stories in order to live. The princess is caged in the consulate. The man with the candy will lead the children into the sea. The naked woman on the ledge outside the window across the way is a suicide, not a photograph. We look for the sermon in the suicide, for the social or moral lesson in the murder of five. We interpret what we see, select the most workable of the multiple choices. We live entirely, especially if we are writers, by the imposition of a narrative line upon disparate images, by the "ideas" with which we have learned to freeze the shifting phantasmagoria which is our actual experience.`},
    {id:'dfwallace',name:'David Foster Wallace',emoji:'🧠',tags:'Encyclopedic · Digressive · Hyper-Observant',
     text:`The enormous, pungent, and extremely well-marketed Maine Lobster Festival is held every late July in the state's midcoast region, meaning the western side of Penobscot Bay, the nerve stem of Maine's lobster industry. What's called the midcoast runs from Owl's Head and Thomaston in the south to Belfast in the north. The region's two main communities are Camden, with its very old money and yachty harbor and five-star restaurants and phenomenal B&Bs, and Rockland, a serious old fishing town that hosts the Festival every summer in historic Harbor Park, right along the water. Tourism and lobster are the midcoast region's two main industries, and they're both warm-weather enterprises, and the Maine Lobster Festival represents less an intersection of the industries than a deliberate collision.`},
    {id:'orwell',name:'George Orwell',emoji:'📝',tags:'Lucid · Argumentative · Economical',
     text:`Most people who bother with the matter at all would admit that the English language is in a bad way, but it is generally assumed that we cannot by conscious action do anything about it. Our civilization is decadent and our language — so the argument runs — must inevitably share in the general collapse. It follows that any struggle against the abuse of language is a sentimental archaism, like preferring candles to electric light or hansom cabs to aeroplanes. Underneath this lies the half-conscious belief that language is a natural growth and not an instrument which we shape for our own purposes. Now, it is clear that the decline of a language must ultimately have political and economic causes: it is not due simply to the bad influence of this or that individual writer.`},
    {id:'russell',name:'Bertrand Russell',emoji:'🧭',tags:'Analytical · Precise · Sceptical',
     text:`Is there any knowledge in the world which is so certain that no reasonable man could doubt it? This question, which at first sight might not seem difficult, is really one of the most difficult that can be asked. When we have realized the obstacles in the way of a straightforward and confident answer, we shall be well launched on the study of philosophy — for philosophy is merely the attempt to answer such ultimate questions, not carelessly and dogmatically, as we do in ordinary life and even in the sciences, but critically, after exploring all that makes such questions puzzling, and after realizing all the vagueness and confusion that underlie our ordinary ideas. In daily life, we assume as certain many things which, on a closer scrutiny, are found to be so full of apparent contradictions that only a great amount of thought enables us to know what it is that we really may believe.`},
  ]
};
const EXEMPLAR_DETAILS={
  zh:{
    zhangailing:{summary:'以精準意象、冷峻觀察與細密心理描寫呈現都市人情。',bestFor:'都市敘事、人物關係、內在矛盾與帶有餘韻的情感文字。',previewSource:'夜晚的城市很安靜，我一個人走在街上，想起過去的事情。',previewResult:'夜色沉下來，街燈隔著薄霧亮著。我獨自走著，心裡浮起一些早已冷卻的事。'},
    shencongwen:{summary:'以平實語言、舒緩節奏與具體景物鋪陳自然和人情。',bestFor:'地方風景、日常生活、鄉土敘事與溫柔克制的人物描寫。',previewSource:'河水從村邊流過，岸上有人收拾漁網，天色慢慢暗了。',previewResult:'河水貼著村子流下去，岸邊的人把漁網一圈圈收好。暮色落在水面，仍可看見細小的波紋。'},
    luxun:{summary:'以簡潔句式、清醒視角與克制諷喻揭示人物和環境。',bestFor:'社會觀察、觀點文章、人物群像與帶有反思力量的敘事。',previewSource:'大家都說這個辦法很好，所以沒有人再問它是否真的有用。',previewResult:'眾人既說它好，事情便算有了結論。至於有沒有用，倒像是不該再問的。'},
    longyingtai:{summary:'以學者思辨為骨架、親身觀察為血肉，冷靜敘述中滲出深情與公共關懷。',bestFor:'社會評論、文化觀察、家族記憶與帶論述厚度的個人敘事。',previewSource:'這個政策推行了很多年，但效果一直不好，基層民眾普遍不滿意。',previewResult:'政策推行多年，落到街巷裡，卻只換來一張張疲憊的臉。我問過市場的菜販、巷口的管理員——沒有人說得出它好在哪裡。'},
    yuqiuyu:{summary:'以學者考據為骨、散文筆法為肉，在歷史遺跡中展開個人思辨與文化論述。',bestFor:'文化評論、旅行書寫、歷史敘事與帶知識深度的感性文字。',previewSource:'這座古城有兩千年歷史，經歷了許多朝代，留下了豐富的文化遺產。',previewResult:'兩千年在這裡不是抽象數字——它在每一塊被踩得光滑的石板上、在城牆縫隙的苔痕裡，靜靜地鋪開。'},
    hushih:{summary:'以清晰命題、層層推論與平實語言建立學術論證。',bestFor:'學術論文、觀點論述、方法論說明與需要邏輯說服力的文字。',previewSource:'這個問題比較複雜，需要從多方面考慮，不能簡單地下結論。',previewResult:'這個問題，依我看來，至少有三個層面值得逐一考察。先說第一個層面：證據是否充分？再說第二個層面：推論是否站得住？末了還有一個層面：我們的結論，經不經得起事實的檢驗？'},
    feixiaotong:{summary:'以概念界定先行、田野材料支撐，在社會分析中融合具體觀察。',bestFor:'社會分析、文化比較、制度說明與帶實證基礎的學術寫作。',previewSource:'這種現象在中國社會很常見，背後反映了某些文化特質。',previewResult:'這種現象，在中國社會裡反覆出現。我說它反覆出現，並不是憑空立論——從我在江村的觀察，到後續在雲南的調查，都能看見同一個模式：表面上看是經濟行為，骨子裡卻是社會關係的再生產。'},
  },
  en:{
    nabokov:{summary:'Elaborate imagery, playful sound patterns and sharply visual phrasing.',bestFor:'Lyrical description, sensory scenes and prose that benefits from close attention to sound.',previewSource:'The garden was bright after the rain, and she walked slowly beneath the trees.',previewResult:'Rain had polished the garden to a small brilliance; beneath the trees, she moved through its green afterglow.'},
    hemingway:{summary:'Sparse vocabulary, direct observation and steady rhythmic sentences.',bestFor:'Action, travel, physical settings and emotionally restrained narrative.',previewSource:'The road was empty. He kept walking because there was nowhere else to go.',previewResult:'The road was empty and he walked on. There was no other place for him to go.'},
    austen:{summary:'Refined social observation, balanced sentences and understated irony.',bestFor:'Character relationships, manners, dialogue and lightly satirical social scenes.',previewSource:'Everyone welcomed the visitor, although none of them knew why he had come.',previewResult:'The visitor was received with every warmth that uncertainty could politely provide.'},
    didion:{summary:'Cool exactitude, rhythmic repetition and the steady gaze of a reporter who refuses to look away.',bestFor:'Social observation, personal essays, cultural diagnosis and prose that derives its power from what it declines to embellish.',previewSource:'Things had changed a lot in the city, and the old neighborhoods were no longer the same.',previewResult:'The city had rewritten itself. Streets I once knew by heart now read like a stranger\'s diary — familiar words in an unfamiliar order.'},
    dfwallace:{summary:'Encyclopedic attention, recursive qualifications and a mind thinking aloud on the page in real time.',bestFor:'Analytical essays, immersive reportage, cultural criticism and prose that earns its length through precision rather than padding.',previewSource:'The event was crowded and noisy, with many different kinds of food being sold.',previewResult:'The sheer sensory density of the thing was overwhelming — a cathedral of fried dough and amplified announcements, every square foot colonized by some species of consumption.'},
    orwell:{summary:'Crystalline clarity, concrete imagery and the ruthless elimination of abstraction.',bestFor:'Argumentative essays, cultural criticism, political analysis and any prose that must persuade through clarity rather than ornament.',previewSource:'The proposal has some problems that need to be addressed before we move forward.',previewResult:'The proposal is unsatisfactory. It is unsatisfactory for three reasons, and those reasons can be stated plainly. First, the figures are wrong. Second, the assumptions behind the figures are questionable. Third, even if the figures were right and the assumptions sound, the proposal would still fail to address the central issue.'},
    russell:{summary:'Stepwise logical unfolding, rigorous qualification and the patient dismantling of received assumptions.',bestFor:'Philosophical argument, critical analysis, conceptual clarification and prose that earns conviction through incremental reasoning.',previewSource:'Many people believe this idea, but it might not be entirely correct.',previewResult:'The view, though widely held, is not one that survives careful examination. It has, it is true, a certain initial plausibility — enough, at any rate, to have persuaded many thoughtful people. But plausibility is not proof; and when we begin to analyse the grounds on which it rests, we find them less solid than they appear.'},
  }
};
function textNodeLabel(element,value){element.childNodes[0].nodeValue=`${value} `;}
function applyWorkspaceMode(mode){
  const changed=workspaceMode!==mode;workspaceMode=mode;if(changed){selectedStyleProfileId=null;selectedStyleReference='';}document.documentElement.lang=mode==='en'?'en-GB':'zh-Hant';document.body.dataset.workspaceMode=mode;
  Object.entries(versionButtons).forEach(([key,button])=>{const active=key===mode;button.classList.toggle('active',active);button.setAttribute('aria-selected',String(active));});
  const copy=ui[mode];const chrome=pageChrome[mode];const apiBadge=document.querySelector('.api-badge');document.title=chrome.title;document.querySelector('.brand').setAttribute('aria-label',chrome.brandAria);document.querySelector('#brand-label').textContent=chrome.brand;document.querySelector('#api-label').textContent=apiBadge.classList.contains('ready')?chrome.apiReady:chrome.apiWaiting;document.querySelector('#history-link').textContent=chrome.history;document.querySelector('#guide-toggle').textContent=chrome.guide;if(operationSummary.textContent==='尚未開始'||operationSummary.textContent==='Not started')operationSummary.textContent=chrome.idle;document.querySelector('.hero h1').innerHTML=copy.heroTitle;document.querySelector('.hero>p:last-child').textContent=copy.heroBody;
  document.querySelector('.author-context-copy .eyebrow').textContent=copy.authorEyebrow;document.querySelector('#author-context-title').textContent=copy.authorTitle;document.querySelector('.author-context-copy p:last-child').textContent=copy.authorBody;document.querySelector('.author-context-panel strong').textContent=copy.anchor;authorContext.placeholder=copy.anchorPlaceholder;
  const libraryCopy=styleLibraryUi[mode];document.querySelector('#style-library-title').textContent=libraryCopy.title;document.querySelector('#style-library-help').textContent=libraryCopy.help;document.querySelector('.style-library-controls>label').textContent=libraryCopy.label;refreshStyleProfiles.textContent=libraryCopy.refresh;document.querySelector('#style-profile-status').textContent=libraryCopy.idle;
  document.querySelector('.text-panel:not(.reference) strong').textContent=copy.article;article.placeholder=copy.articlePlaceholder;document.querySelector('.text-panel.reference strong').textContent=copy.reference;reference.placeholder=copy.referencePlaceholder;
  document.querySelector('#control-title').textContent=copy.control;document.querySelector('.control-intro p:last-child').textContent=copy.controlBody;document.querySelector('.language-picker span').textContent=copy.output;document.querySelector('.language-picker small').textContent=copy.outputHelp;const processCopy=processingUi[mode];document.querySelector('.mode-picker span').textContent=processCopy.label;document.querySelector('.mode-picker small').textContent=processCopy.help;processingMode.options[0].textContent=processCopy.turbo;processingMode.options[1].textContent=processCopy.fast_reproduce;processingMode.options[2].textContent=processCopy.standard_reproduce;processingMode.options[3].textContent=processCopy.test_mode_1;processingMode.options[4].textContent=processCopy.test_mode_2;processingMode.options[5].textContent=processCopy.brute_force;
  outputLanguage.replaceChildren(...copy.outputs.map(([value,label])=>{const option=document.createElement('option');option.value=value;option.textContent=label;return option;}));outputLanguage.value=selectedOutput[mode];
  document.querySelectorAll('.sliders>label:not(.language-picker):not(.mode-picker)').forEach((label,index)=>{textNodeLabel(label.querySelector('span'),copy.sliderNames[index]);label.querySelector('small').textContent=copy.sliderHelp[index];});document.querySelector('#api-key-apply').textContent=copy.apiKeyApply;document.querySelector('.api-key-note').textContent=copy.apiKeyNote;document.querySelector('#api-key-input').placeholder=copy.apiKeyPlaceholder;
  document.querySelector('.consent span').textContent=copy.consent;document.querySelector('#risk-note').textContent=copy.risk;submitButton.querySelector('span').textContent=copy.submit;
  document.querySelector('.result-header h2').textContent=copy.result;document.querySelector('#copy-button').textContent=copy.copy;document.querySelector('.editable-result>span').textContent=copy.editable;document.querySelector('#quality-title').textContent=copy.quality;document.querySelector('.quality-heading>small').textContent=copy.qualityNote;
  const metricNames=[copy.metricNames[0],copy.metricNames[1],processCopy.genre,...copy.metricNames.slice(2)];const metricHelp=[copy.metricHelp[0],copy.metricHelp[1],processCopy.genreHelp,...copy.metricHelp.slice(2)];document.querySelectorAll('.metric-card').forEach((card,index)=>{card.querySelector('span').textContent=metricNames[index];card.querySelector('small').textContent=metricHelp[index];});document.querySelector('.parameter-card h3').textContent=copy.parameters;
  const summaries=document.querySelectorAll('.result details summary');summaries[0].textContent=copy.report;summaries[1].textContent=copy.profile;document.querySelector('#operation-title').textContent=copy.console;document.querySelector('#generation-wait span:last-child').textContent=copy.waiting;apiTestButton.textContent=copy.apiTest;zhipuTestButton.textContent=copy.zhipuTest;siliconflowTestButton.textContent=copy.siliconflowTest;volcengineTestButton.textContent=copy.volcengineTest;document.querySelectorAll('.log-head span').forEach((item,index)=>item.textContent=copy.logHeads[index]);const empty=document.querySelector('.log-empty');if(empty)empty.textContent=copy.logEmpty;document.querySelector('footer').textContent=copy.footer;
  if(lastQualityMetrics)renderQualityMetrics(lastQualityMetrics);if(lastStyleProfile)renderStyleProfile(lastStyleProfile);loadStyleProfiles(mode);renderExemplars(mode);updateApiBadgeState();updateAuthorContextStyling();syncReproductionRiskControls();
}
versionButtons.zh.addEventListener('click',()=>applyWorkspaceMode('zh'));versionButtons.en.addEventListener('click',()=>applyWorkspaceMode('en'));outputLanguage.addEventListener('change',()=>selectedOutput[workspaceMode]=outputLanguage.value);

// ── Processing mode modal (all 5 modes) & author context validation ───
const modeNoticeOverlay = document.querySelector('#mode-notice-overlay');
const modeNoticeClose = document.querySelector('#mode-notice-close');
const modeNoticeConfirm = document.querySelector('#mode-notice-confirm');
const modeNoticeDontShow = document.querySelector('#mode-notice-dont-show');

const MODE_NOTICES = {
  zh: {
    turbo: {
      title: '⚡ 極速復現模式 · 使用說明',
      body: `<p><strong>極速復現</strong>是最快的基本風格重寫管線：</p>
<ol>
  <li><strong>風格分析</strong> — 從參考文字提取風格特徵</li>
  <li><strong>風格重寫</strong> — 直接重寫，不設門檻驗收</li>
</ol>
<hr>
<p><strong>⚠️ 注意事項：</strong></p>
<ul>
  <li>有風格快取時 1 次 API，未命中時 2 次</li>
  <li>不含品質評估、不含去 AI 偵測、不含人味編輯</li>
  <li>本機檢查只提示問題，不自動修復</li>
</ul>
<hr>
<p><strong>⏱ 預估等待時間：</strong>約 15–90 秒；風格快取命中時通常較快</p>
<p><strong>📊 適合：</strong>快速草稿、測試參考風格是否合適、短篇文字</p>`
    },
    fast_reproduce: {
      title: '✍️ 快速復現模式 · 使用說明',
      body: `<p><strong>快速復現</strong>在速度與品質之間取得平衡：</p>
<ol>
  <li><strong>風格分析</strong> — 從參考文字提取風格特徵</li>
  <li><strong>風格重寫</strong> — 以 50% 硬規則通過率進行重寫</li>
  <li><strong>本機評估</strong> — 檢查事實、篇幅、語言和風格分布</li>
  <li><strong>必要時局部修復</strong> — 只處理嚴重問題段落</li>
</ol>
<hr>
<p><strong>⚠️ 注意事項：</strong></p>
<ul>
  <li>通常 1–2 次 API，嚴重問題時最多 3 次</li>
  <li>品質分數由本機規則估算，不含去 AI 偵測及人味編輯</li>
  <li>適合需要一定品質但不想等待太久的場景</li>
</ul>
<hr>
<p><strong>⏱ 預估等待時間：</strong>通常 30–90 秒；觸發局部修復時約 1–2 分鐘</p>
<p><strong>📊 適合：</strong>部落格文章、社群貼文、需要基本品質又不想等太久</p>`
    },
    standard_reproduce: {
      title: '📝 標準復現模式 · 使用說明',
      body: `<p><strong>標準復現</strong>是完整的風格還原管線，專注文筆品質：</p>
<ol>
  <li><strong>風格分析</strong> — 從參考文字提取完整風格特徵</li>
  <li><strong>風格重寫</strong> — 以 70% 硬規則通過率重寫，未達標段落自動修復</li>
  <li><strong>本機完整驗收</strong> — 事實、篇幅、文風和資訊完整度</li>
  <li><strong>選擇性模型評估</strong> — 只有本機判定不確定時追加</li>
</ol>
<hr>
<p><strong>⚠️ 注意事項：</strong></p>
<ul>
  <li>通常 2–3 次 API，複雜文章最多 4 次</li>
  <li>不含去 AI 偵測及人味編輯</li>
  <li>專注風格還原品質，適合對文筆有要求的場景</li>
</ul>
<hr>
<p><strong>⏱ 預估等待時間：</strong>通常 1–3 分鐘；複雜長文可能約 4 分鐘</p>
<p><strong>📊 適合：</strong>長篇文章、需要高品質風格還原、不介意保留部分 AI 特徵</p>`
    },
    test_mode_1: {
      title: '⚡ 快速隱身 · Humanizer-zh 改寫模式',
      body: `<p><strong>測試模式一</strong>是簡化的 Humanizer-zh 改寫管線，不含去 AI 隱身處理：</p>
	<ol>
	  <li><strong>風格分析</strong>（DeepSeek v4-pro）— 從參考文字提取抽象風格特徵</li>
	  <li><strong>風格重寫</strong>（DeepSeek v4-pro）— 以 70% 硬規則通過率進行風格遷移</li>
	  <li><strong>品質評估</strong>（DeepSeek）— 事實保留、風格相似度、資訊完整度</li>
	  <li><strong>Humanizer-zh 最終改寫</strong>（DeepSeek v4-pro）— 注入個人視角與具體細節，移除 24 類 AI 模式、禁用 19 個 AI 高頻詞，遵循 6 條生動寫作原則</li>
	</ol>
	<hr>
	<p><strong>🧬 Humanizer-zh 核心內容：</strong></p>
	<ul>
	  <li><strong>24 類 AI 模式</strong> — 4 組（內容／語言文法／風格／溝通）× 6 類，逐類偵測與規避</li>
	  <li><strong>19 個禁用 AI 詞彙</strong> — 明確禁止在改寫文字中出現</li>
	  <li><strong>6 條生動寫作原則</strong> — 有觀點、變化節奏、承認複雜性、用「我」、允許混亂、具體感受</li>
	  <li><strong>Few-shot 對比範例</strong> — 6 組 AI vs 人類寫法對比，引導改寫方向</li>
	</ul>
	<hr>
	<p><strong>⚠️ 注意事項：</strong></p>
	<ul>
	  <li>僅需 <strong>DeepSeek</strong> API 金鑰</li>
	  <li>不含去 AI 隱身管線（無跨模型指紋混合）、不含句子級精修</li>
	  <li>適合想要 Humanizer-zh 改寫品質但不需要三模型指紋混合的場景</li>
	</ul>
	<hr>
	<p><strong>⏱ 預估時間：</strong>約 5–7 分鐘，4–6 次 API 呼叫</p>
	<p><strong>📊 適合：</strong>需要去 AI 寫作痕跡、保留個人語氣，但不想設定多組金鑰的場景</p>
	<p style="color:#9f3d32;"><strong>此為測試模式，輸出務必人工核對。</strong></p>`
    },
    test_mode_2: {
      title: '💀 強力隱身 · 隱身管線 + Humanizer-zh + 句子精修',
      body: `<p><strong>測試模式二</strong>先跑完整標準隱身管線，以 Humanizer-zh 改寫收尾，再針對性精修殘餘 AI 句型：</p>
		<ol>
		  <li><strong>風格分析</strong>（DeepSeek v4-pro）— 從參考文字提取抽象風格特徵</li>
		  <li><strong>標準隱身管線</strong>（DS + GLM + 豆包）— 標準 rewrite → 硬規則驗收+修復 → 品質評估 → 偵測規避 → 人味編輯 → 規避掃描 → 段落注入 → 困惑度破壞 → 人類雜訊注入</li>
		  <li><strong>Humanizer-zh 最終改寫</strong>（DeepSeek v4-pro）— 在隱身管線之上注入個人視角與具體細節</li>
			  <li><strong>句子級 AI 模式掃描 + 針對性精修</strong>（本機檢測 + DeepSeek v4-pro）— 掃描全文每句是否殘留 AI 模板／禁用詞／填充語／宣傳式語言／長句，標記問題句後僅針對該句進行精修，合格句子原封不動保留</li>
		</ol>
		<hr>
		<p><strong>🧬 Humanizer-zh 核心內容：</strong></p>
		<ul>
		  <li><strong>24 類 AI 模式</strong> — 4 組（內容／語言文法／風格／溝通）× 6 類，逐類偵測與規避</li>
		  <li><strong>19 個禁用 AI 詞彙</strong> — 明確禁止在改寫文字中出現</li>
		  <li><strong>6 條生動寫作原則</strong> — 有觀點、變化節奏、承認複雜性、用「我」、允許混亂、具體感受</li>
		  <li><strong>Few-shot 對比範例</strong> — 6 組 AI vs 人類寫法對比，引導改寫方向</li>
		</ul>
		<hr>
		<p><strong>⚠️ 注意事項：</strong></p>
		<ul>
		  <li>需要 <strong>DeepSeek + GLM + 豆包</strong> 三個 API 金鑰</li>
			  <li>問題句 ≥ 2 句且 ≤ 60% 篇幅時才觸發精修；1 句或 > 60% 時跳過</li>
		  <li>隱身管線進行跨模型指紋混合；Humanizer-zh 確保最終輸出具備個人視角與具體細節</li>
		  <li>句子精修是最後一道關卡：只改有問題的句子，合格句子原封不動</li>
		</ul>
		<hr>
		<p><strong>🔍 句子級精修檢測項目（本機，零 API 成本）：</strong></p>
		<ul>
		  <li>禁用詞匹配（19 個 AI 高頻詞）</li>
		  <li>填充短語（值得注意的是、眾所週知…）</li>
		  <li>否定排比（不是……而是……、不僅……更是……）</li>
		  <li>虛假範圍（從……到……、無論是……還是……）</li>
		  <li>模糊歸因（研究表明、專家指出…）</li>
		  <li>宣傳語言（革命性、顛覆性、前所未有…）</li>
		  <li>抽象名詞場疊（化/性/度 ≥3 次／句）</li>
		  <li>過度限定密度（可能、或許、在一定程度上…）</li>
		  <li>正向收束（具有重要意義、指明了方向…）</li>
		  <li>句長 > 60 字</li>
		</ul>
		<hr>
		<p><strong>⏱ 預估時間：</strong>約 7–9 分鐘，10–12 次 API 呼叫</p>
		<p><strong>📊 適合：</strong>需要去 AI 偵測同時保留個人語氣、具體細節和視角的場景</p>
		<p style="color:#9f3d32;"><strong>此為實驗性模式，輸出務必人工核對。</strong></p>`
	    },

	    brute_force: {
      title: '🔥 暴力模式 · 使用說明',
      body: `<p><strong>暴力模式</strong>以多語言翻譯鏈進行實驗性改寫：</p>
	<ol>
	  <li><strong>快速復現初稿</strong> — 以 DeepSeek V4-Flash 快速取得風格初稿</li>
	  <li><strong>第 1 跳</strong>（DeepSeek，高溫 1.2）— 中→英（或英→日，依輸出語言自動切換）</li>
	  <li><strong>第 2 跳</strong>（GLM，高溫 1.2）— 英→日（或日→中）</li>
	  <li><strong>第 3 跳</strong>（Qwen/SiliconFlow，低溫 0.3）— 日→中（或中→英），不同模型家族回譯定稿</li>
	</ol>
	<hr>
	<p><strong>🌐 動態翻譯路由：</strong></p>
	<ul>
	  <li>輸出繁體／簡體中文 → 翻譯鏈：<strong>中→英→日→中</strong></li>
	  <li>輸出英文（英式／美式）→ 翻譯鏈：<strong>英→日→中→英</strong></li>
	</ul>
	<hr>
	<p><strong>⚠️ 必要條件：</strong></p>
	<ul>
	  <li>需同時設定 <strong>DeepSeek + GLM + SiliconFlow</strong> 三個 API 金鑰</li>
	  <li>缺少任一 Provider 會直接拒絕任務，不扣除 API 額度</li>
	</ul>
	<hr>
	<p><strong>⏱ 預估時間：</strong>5–6 次 API 呼叫（風格分析 + 重寫 + 3 跳），約 3–6 分鐘</p>
	<p><strong>📊 適合：</strong>需要最強去 AI 效果且接受資訊可能有輕微損耗的場景</p>
	<p style="color:#9f3d32;"><strong>⚠️ 實驗性模式：多跳翻譯可能導致事實細節偏移、數字錯誤或語意漂移，請務必人工審閱並修正。翻譯鏈失敗時會退回快速復現初稿並明確標示。</strong></p>`
    },
    },
  en: {
    turbo: {
      title: '⚡ Turbo Reproduce · Instructions',
      body: `<p><strong>Turbo Reproduce</strong> is the fastest basic style rewrite pipeline:</p>
<ol>
  <li><strong>Style analysis</strong> — extract style features from reference text</li>
  <li><strong>Style rewrite</strong> — direct rewrite, no threshold enforcement</li>
</ol>
<hr>
<p><strong>⚠️ Notes:</strong></p>
<ul>
  <li>1 API call with a cached style profile, otherwise 2</li>
  <li>No quality evaluation, no AI detection evasion, no humanization</li>
  <li>Local checks report issues without automatic repair</li>
</ul>
<hr>
<p><strong>⏱ Estimated wait:</strong> roughly 15–90 seconds; usually faster with a cached style profile</p>
<p><strong>📊 Best for:</strong> Quick drafts, testing reference style fit, short texts</p>`
    },
    fast_reproduce: {
      title: '✍️ Fast Reproduce · Instructions',
      body: `<p><strong>Fast Reproduce</strong> balances speed and quality:</p>
<ol>
  <li><strong>Style analysis</strong> — extract style features from reference text</li>
  <li><strong>Style rewrite</strong> — 50% hard-rule pass rate</li>
  <li><strong>Local evaluation</strong> — check facts, length, language and style distribution</li>
  <li><strong>Targeted repair when needed</strong> — only repair critical paragraphs</li>
</ol>
<hr>
<p><strong>⚠️ Notes:</strong></p>
<ul>
  <li>Normally 1–2 API calls; critical issues may require a third</li>
  <li>Local quality estimates, with no AI detection evasion or humanization</li>
  <li>Good for when you want decent quality without a long wait</li>
</ul>
<hr>
<p><strong>⏱ Estimated wait:</strong> normally 30–90 seconds; roughly 1–2 minutes if targeted repair is triggered</p>
<p><strong>📊 Best for:</strong> Blog posts, social media, needs basic quality without long waits</p>`
    },
    standard_reproduce: {
      title: '📝 Standard Reproduce · Instructions',
      body: `<p><strong>Standard Reproduce</strong> is the full style reproduction pipeline focused on writing quality:</p>
<ol>
  <li><strong>Style analysis</strong> — full feature extraction from reference text</li>
  <li><strong>Style rewrite</strong> — 70% hard-rule pass rate, failing paragraphs auto-repaired</li>
  <li><strong>Full local validation</strong> — facts, length, style and information completeness</li>
  <li><strong>Selective model evaluation</strong> — added only when local checks are uncertain</li>
</ol>
<hr>
<p><strong>⚠️ Notes:</strong></p>
<ul>
  <li>Normally 2–3 API calls; complex articles may require 4</li>
  <li>No AI detection evasion or humanization</li>
  <li>Focused on style reproduction quality for writing-critical scenarios</li>
</ul>
<hr>
<p><strong>⏱ Estimated wait:</strong> normally 1–3 minutes; complex long-form articles may take about 4 minutes</p>
<p><strong>📊 Best for:</strong> Long-form articles, high-quality style reproduction, ok with some AI traces</p>`
    },
    test_mode_1: {
      title: '⚡ Fast Stealth · Humanizer-zh Rewrite',
      body: `<p><strong>Test Mode 1</strong> is a simplified Humanizer-zh rewrite pipeline without anti-AI stealth processing:</p>
	<ol>
	  <li><strong>Style Analysis</strong> (DeepSeek v4-pro) — extract abstract style features from reference text</li>
	  <li><strong>Style Rewrite</strong> (DeepSeek v4-pro) — rewrite with 70% hard-rule acceptance rate</li>
	  <li><strong>Quality Evaluation</strong> (DeepSeek) — fact preservation, style similarity, information completeness</li>
	  <li><strong>Humanizer-zh Final Pass</strong> (DeepSeek v4-pro) — inject personal perspective and concrete detail, remove 24 AI pattern categories, 19 banned vocabulary items, apply 6 lively-writing principles</li>
	</ol>
	<hr>
	<p><strong>🧬 Humanizer-zh Core:</strong></p>
	<ul>
	  <li><strong>24 AI patterns</strong> — 4 groups (content/grammar/style/communication) × 6 categories</li>
	  <li><strong>19 banned AI vocabulary items</strong> — explicitly forbidden in the output</li>
	  <li><strong>6 lively-writing principles</strong> — opinion, varied rhythm, acknowledge complexity, use "I", allow messiness, concrete feelings</li>
	  <li><strong>Few-shot contrast examples</strong> — 6 pairs of AI vs human writing</li>
	</ul>
	<hr>
	<p><strong>⚠️ Notes:</strong></p>
	<ul>
	  <li>Only requires <strong>DeepSeek</strong> API key</li>
	  <li>No stealth pipeline (no cross-model fingerprint mixing), no sentence polish</li>
	  <li>Best for scenarios wanting Humanizer-zh quality without setting up multiple API keys</li>
	</ul>
	<hr>
	<p><strong>⏱ Estimated time:</strong> ~5–7 min, 4–6 API calls</p>
	<p><strong>📊 Best for:</strong> removing AI writing traces and preserving personal voice without multi-key configuration</p>
	<p style="color:#9f3d32;"><strong>Always review the output manually.</strong></p>`
    },
    test_mode_2: {
      title: '💀 Power Stealth · Stealth Pipeline + Humanizer-zh + Sentence Polish',
      body: `<p><strong>Test Mode 2</strong> runs the full Standard Stealth pipeline, applies Humanizer-zh, then runs targeted sentence-level polish for residual AI patterns:</p>
		<ol>
		  <li><strong>Style Analysis</strong> (DeepSeek v4-pro) — extract abstract style features from reference text</li>
		  <li><strong>Standard Stealth Pipeline</strong> (DS + GLM + Doubao) — standard rewrite → hard-rule gate+repair → quality evaluation → detection evasion → humanization → sweep → paragraph injection → perplexity disruption → imperfection injection</li>
		  <li><strong>Humanizer-zh Final Pass</strong> (DeepSeek v4-pro) — injects personal perspective and concrete detail on top of the stealth pipeline output</li>
			  <li><strong>Sentence-Level AI Pattern Scan + Targeted Polish</strong> (local detection + DeepSeek v4-pro) — scans every sentence for residual AI templates, banned vocabulary, filler phrases, promotional language, and excessive length; marks problematic sentences and rewrites only those, keeping clean sentences verbatim</li>
		</ol>
		<hr>
		<p><strong>🧬 Humanizer-zh Core (final layer):</strong></p>
		<ul>
		  <li><strong>24 AI patterns</strong> — 4 groups (content/grammar/style/communication) × 6 categories</li>
		  <li><strong>19 banned AI vocabulary items</strong> — explicitly forbidden in the output</li>
		  <li><strong>6 lively-writing principles</strong> — opinion, varied rhythm, acknowledge complexity, use "I", allow messiness, concrete feelings</li>
		  <li><strong>Few-shot contrast examples</strong> — 6 pairs of AI vs human writing</li>
		</ul>
		<hr>
		<p><strong>⚠️ Notes:</strong></p>
		<ul>
		  <li>Requires <strong>DeepSeek + GLM + Doubao</strong> API keys</li>
			  <li>Sentence polish only triggers when ≥2 sentences are flagged and ≤60% of total; 1 sentence or >60% skips the pass</li>
		  <li>Stealth pipeline handles cross-model fingerprint mixing; Humanizer-zh ensures personal voice and concrete detail in the final output</li>
		  <li>Sentence polish is the final gate: only problematic sentences are rewritten; clean sentences stay untouched</li>
		</ul>
		<hr>
		<p><strong>🔍 Sentence-Level Detection Items (local, zero API cost):</strong></p>
		<ul>
		  <li>Banned vocabulary match (19 AI high-frequency words)</li>
		  <li>Filler phrases (it is worth noting, as is well known…)</li>
		  <li>Negative parallelism (not… but…, not merely… it is…)</li>
		  <li>False scope (from… to…, whether… or…)</li>
		  <li>Vague attribution (studies show, experts suggest…)</li>
		  <li>Promotional language (revolutionary, groundbreaking, unprecedented…)</li>
		  <li>Abstract noun stacking (化/性/度 ≥3 per sentence)</li>
		  <li>Over-qualification density (perhaps, to some extent…)</li>
		  <li>Positive conclusion (paves the way, holds great significance…)</li>
		  <li>Sentence length > 60 characters (Chinese) or > 30 words (English)</li>
		</ul>
		<hr>
		<p><strong>⏱ Estimated time:</strong> ~7–9 minutes, 10–12 API calls</p>
		<p><strong>📊 Best for:</strong> scenarios requiring both AI-detection evasion and preservation of personal voice, concrete detail, and perspective</p>
		<p style="color:#9f3d32;"><strong>This is an experimental mode; always review the output manually.</strong></p>`
	    },

	    brute_force: {
      title: '🔥 Brute Force · Instructions',
      body: `<p><strong>Brute Force</strong> uses a multi-language translation chain to structurally destroy AI fingerprints:</p>
	<ol>
	  <li><strong>Fast Reproduce Draft</strong> — quick first draft via DeepSeek V4-Flash</li>
	  <li><strong>Hop 1: ZH→EN</strong> (DeepSeek, temp 1.2) — SVO word order restructures syntax</li>
	  <li><strong>Hop 2: EN→JA</strong> (GLM, temp 1.2) — SOV word order + honorifics disrupt token traces</li>
	  <li><strong>Hop 3: JA→ZH</strong> (Qwen/SiliconFlow, temp 0.3) — cross-family back-translation finalisation</li>
	</ol>
	<hr>
	<p><strong>🌐 Dynamic Routing:</strong></p>
	<ul>
	  <li>Chinese output (Traditional/Simplified) → chain: <strong>ZH→EN→JA→ZH</strong></li>
	  <li>English output (GB/US) → chain: <strong>EN→JA→ZH→EN</strong></li>
	</ul>
	<hr>
	<p><strong>⚠️ Requirements:</strong></p>
	<ul>
	  <li>All three API keys required: <strong>DeepSeek + GLM + SiliconFlow</strong></li>
	  <li>Missing any provider will reject the job before any API call — no quota consumed</li>
	</ul>
	<hr>
	<p><strong>⏱ Estimated time:</strong> 5–6 API calls (style + rewrite + 3 hops), ~3–6 minutes</p>
	<p><strong>📊 Best for:</strong> Strongest anti-AI effect, when slight factual drift is acceptable</p>
	<p style="color:#9f3d32;"><strong>Experimental mode: multi-hop translation may cause factual drift, number errors, or semantic shift. Always review and correct manually. Failed chains fall back to the fast-reproduce draft with clear labelling.</strong></p>`
    }
  }
};

function getModeNoticeKey(mode) { return 'mode_notice_' + mode; }

function showModeNotice(mode) {
  const notice = MODE_NOTICES[workspaceMode] && MODE_NOTICES[workspaceMode][mode];
  if (!notice) return;
  document.querySelector('#mode-notice-title').textContent = notice.title;
  document.querySelector('#mode-notice-body').innerHTML = notice.body;
  document.querySelector('#mode-notice-dont-show-label').textContent = workspaceMode === 'en' ? "Don't show again" : '下次不再顯示';
  document.querySelector('#mode-notice-confirm-label').textContent = workspaceMode === 'en' ? 'Got it' : '我明白了';
  modeNoticeDontShow.checked = false;
  modeNoticeOverlay.hidden = false;
}

function hideModeNotice(mode) {
  modeNoticeOverlay.hidden = true;
  if (modeNoticeDontShow.checked) {
    try { localStorage.setItem(getModeNoticeKey(mode), '1'); } catch (_) {}
  }
}

let currentNoticeMode = null;

function openNoticeForMode(mode) {
  currentNoticeMode = mode;
  try {
    if (localStorage.getItem(getModeNoticeKey(mode)) === '1') return;
  } catch (_) {}
  showModeNotice(mode);
}

function updateAuthorContextStyling() {
  const copy = ui[workspaceMode];
  const label = document.querySelector('.author-context-panel strong');
  const countEl = document.querySelector('#author-context-count');
  label.textContent = copy.anchor;
  authorContext.placeholder = copy.anchorPlaceholder;
  countEl.style.color = '';
  label.style.color = '';
}

const reproductionModes = new Set(['turbo', 'fast_reproduce', 'standard_reproduce']);
const savedRiskValues = {
  error: Number(document.querySelector('#error').value),
  grammar: Number(document.querySelector('#grammar').value),
};

function syncReproductionRiskControls() {
  const reproduce = reproductionModes.has(processingMode.value);
  for (const inputId of ['error', 'grammar']) {
    const input = document.querySelector(`#${inputId}`);
    const output = document.querySelector(`#${inputId}-value`);
    if (reproduce) {
      if (!input.disabled) savedRiskValues[inputId] = Number(input.value);
      input.value = '0';
      output.value = '0%';
      input.disabled = true;
      input.closest('label').hidden = true;
    } else {
      const wasDisabled = input.disabled;
      input.disabled = false;
      input.closest('label').hidden = false;
      if (wasDisabled) {
        input.value = String(savedRiskValues[inputId] || 0);
        output.value = `${input.value}%`;
      }
    }
  }
  document.querySelector('#risk-note').hidden = reproduce || (
    Number(document.querySelector('#error').value) === 0
    && Number(document.querySelector('#grammar').value) === 0
  );
}

processingMode.addEventListener('change', () => {
  updateAuthorContextStyling();
  syncReproductionRiskControls();
  openNoticeForMode(processingMode.value);
});

modeNoticeClose.addEventListener('click', () => hideModeNotice(currentNoticeMode));
modeNoticeConfirm.addEventListener('click', () => hideModeNotice(currentNoticeMode));
modeNoticeOverlay.addEventListener('click', (e) => {
  if (e.target === modeNoticeOverlay) hideModeNotice(currentNoticeMode);
});

authorContext.addEventListener('input', () => {
  updateAuthorContextStyling();
});

function updateCount(input,id){document.querySelector(id).textContent=`${input.value.length} / ${input.maxLength}`;}
article.addEventListener('input',()=>updateCount(article,'#article-count'));
reference.addEventListener('input',()=>{updateCount(reference,'#reference-count');if(selectedStyleProfileId&&reference.value!==selectedStyleReference){selectedStyleProfileId=null;selectedStyleReference='';styleProfileSelect.value='';document.querySelector('#style-profile-status').textContent=styleLibraryUi[workspaceMode].idle;}});
authorContext.addEventListener('input',()=>updateCount(authorContext,'#author-context-count'));
pairs.forEach(([inputId,outputId])=>document.querySelector(`#${inputId}`).addEventListener('input',event=>{document.querySelector(`#${outputId}`).value=`${event.target.value}%`;document.querySelector('#risk-note').hidden=Number(document.querySelector('#error').value)===0&&Number(document.querySelector('#grammar').value)===0;}));

// ── Form field persistence via localStorage ──────────────────────────
const DRAFT_KEYS = {article: 'draft_article', reference: 'draft_reference', author: 'draft_author'};
let _saveTimer = null;
function saveDraftFields() {
  try {
    localStorage.setItem(DRAFT_KEYS.article, article.value);
    localStorage.setItem(DRAFT_KEYS.reference, reference.value);
    localStorage.setItem(DRAFT_KEYS.author, authorContext.value);
    localStorage.setItem('draft_mode', workspaceMode);
  } catch (_) {}
}
function restoreDraftFields() {
  try {
    const savedMode = localStorage.getItem('draft_mode');
    if (savedMode && savedMode !== workspaceMode) return;
    const a = localStorage.getItem(DRAFT_KEYS.article);
    const r = localStorage.getItem(DRAFT_KEYS.reference);
    const c = localStorage.getItem(DRAFT_KEYS.author);
    if (a) { article.value = a; updateCount(article, '#article-count'); }
    if (r) { reference.value = r; updateCount(reference, '#reference-count'); }
    if (c) { authorContext.value = c; updateCount(authorContext, '#author-context-count'); }
  } catch (_) {}
}
function clearDraftFields() {
  try {
    Object.values(DRAFT_KEYS).forEach(k => localStorage.removeItem(k));
  } catch (_) {}
}
function debouncedSaveDraft() {
  clearTimeout(_saveTimer);
  _saveTimer = setTimeout(saveDraftFields, 300);
}
article.addEventListener('input', debouncedSaveDraft);
reference.addEventListener('input', debouncedSaveDraft);
authorContext.addEventListener('input', debouncedSaveDraft);

async function loadStyleProfiles(mode=workspaceMode){
  const requestedMode=mode;const libraryCopy=styleLibraryUi[requestedMode];const status=document.querySelector('#style-profile-status');status.textContent=libraryCopy.loading;refreshStyleProfiles.disabled=true;
  try{
    const response=await fetch(`/api/style-profiles?workspace_mode=${requestedMode}`,{cache:'no-store'});const items=await response.json();if(!response.ok)throw new Error();if(workspaceMode!==requestedMode)return;
    const none=document.createElement('option');none.value='';none.textContent=libraryCopy.none;styleProfileSelect.replaceChildren(none,...items.map(item=>{const option=document.createElement('option');option.value=String(item.id);const date=new Date(item.last_used_at).toLocaleString(requestedMode==='en'?'en-GB':'zh-Hant');option.textContent=`#${item.id} · ${date} · ${item.reference_preview.replace(/\s+/g,' ').slice(0,54)}`;return option;}));
    if(selectedStyleProfileId&&items.some(item=>item.id===selectedStyleProfileId)){styleProfileSelect.value=String(selectedStyleProfileId);status.textContent=libraryCopy.selected(selectedStyleProfileId);}else{selectedStyleProfileId=null;selectedStyleReference='';status.textContent=items.length?libraryCopy.idle:libraryCopy.empty;}
  }catch(_error){if(workspaceMode===requestedMode)status.textContent=libraryCopy.failed;}
  finally{if(workspaceMode===requestedMode)refreshStyleProfiles.disabled=false;}
}
async function selectStyleProfile(profileId){
  const status=document.querySelector('#style-profile-status');if(!profileId){selectedStyleProfileId=null;selectedStyleReference='';status.textContent=styleLibraryUi[workspaceMode].idle;return;}
  const response=await fetch(`/api/style-profiles/${encodeURIComponent(profileId)}`,{cache:'no-store'});const data=await readJsonResponse(response);if(!response.ok)throw new Error(apiError(data,styleLibraryUi[workspaceMode].failed));if(data.workspace_mode!==workspaceMode)throw new Error(workspaceMode==='en'?'This style profile belongs to another version.':'此風格檔案屬於另一個版本。');selectedStyleProfileId=data.id;selectedStyleReference=data.style_reference_text;reference.value=data.style_reference_text;updateCount(reference,'#reference-count');styleProfileSelect.value=String(data.id);status.textContent=styleLibraryUi[workspaceMode].selected(data.id);
}
styleProfileSelect.addEventListener('change',async()=>{try{await selectStyleProfile(Number(styleProfileSelect.value)||null);}catch(error){selectedStyleProfileId=null;selectedStyleReference='';styleProfileSelect.value='';showError(error.message);}});
refreshStyleProfiles.addEventListener('click',()=>loadStyleProfiles(workspaceMode));

// ── Style Exemplars ──────────────────────────────────────────────────
const EXEMPLAR_STORAGE_KEYS={
  favorites:'style-imprint-exemplar-favorites',
  recent:'style-imprint-exemplar-recent'
};
const exemplarState={
  selected:{zh:null,en:null},
  filter:{zh:'all',en:'all'},
  query:{zh:'',en:''},
  applied:{zh:null,en:null}
};
function readExemplarStorage(key){
  try{
    const value=JSON.parse(localStorage.getItem(key)||'[]');
    return Array.isArray(value)?value.filter(item=>typeof item==='string'):[];
  }catch(_error){return [];}
}
function writeExemplarStorage(key,value){
  try{localStorage.setItem(key,JSON.stringify(value));}catch(_error){/* Storage is optional. */}
}
function exemplarStorageId(mode,id){return `${mode}:${id}`;}
function exemplarIsFavorite(mode,id){return readExemplarStorage(EXEMPLAR_STORAGE_KEYS.favorites).includes(exemplarStorageId(mode,id));}
function toggleExemplarFavorite(mode,id){
  const key=exemplarStorageId(mode,id);
  const favorites=readExemplarStorage(EXEMPLAR_STORAGE_KEYS.favorites);
  const next=favorites.includes(key)?favorites.filter(item=>item!==key):[key,...favorites];
  writeExemplarStorage(EXEMPLAR_STORAGE_KEYS.favorites,next);
}
function rememberExemplar(mode,id){
  const key=exemplarStorageId(mode,id);
  const recent=readExemplarStorage(EXEMPLAR_STORAGE_KEYS.recent).filter(item=>item!==key);
  writeExemplarStorage(EXEMPLAR_STORAGE_KEYS.recent,[key,...recent].slice(0,12));
}
function exemplarDetail(mode,id){
  return EXEMPLAR_DETAILS[mode]?.[id]||{summary:'',bestFor:'',previewSource:'',previewResult:''};
}
function exemplarMatches(exemplar,mode,query){
  if(!query)return true;
  const detail=exemplarDetail(mode,exemplar.id);
  const haystack=[exemplar.name,exemplar.tags,detail.summary,detail.bestFor].join(' ').toLocaleLowerCase();
  return haystack.includes(query.toLocaleLowerCase());
}
function filteredExemplars(mode){
  const all=EXEMPLARS[mode]||[];
  const filter=exemplarState.filter[mode];
  const query=exemplarState.query[mode].trim();
  const favorites=readExemplarStorage(EXEMPLAR_STORAGE_KEYS.favorites);
  const recent=readExemplarStorage(EXEMPLAR_STORAGE_KEYS.recent);
  let items=all.filter(exemplar=>{
    const key=exemplarStorageId(mode,exemplar.id);
    if(filter==='favorites'&&!favorites.includes(key))return false;
    if(filter==='recent'&&!recent.includes(key))return false;
    return exemplarMatches(exemplar,mode,query);
  });
  if(filter==='recent')items=items.sort((a,b)=>recent.indexOf(exemplarStorageId(mode,a.id))-recent.indexOf(exemplarStorageId(mode,b.id)));
  return items;
}
function buildExemplarTags(text,className){
  const wrapper=document.createElement('div');wrapper.className=className;
  text.split('·').map(tag=>tag.trim()).filter(Boolean).forEach(tag=>{
    const item=document.createElement('span');item.textContent=tag;wrapper.append(item);
  });
  return wrapper;
}
function buildExemplarPreviewSection(title,content){
  const section=document.createElement('section');section.className='exemplar-preview-section';
  const heading=document.createElement('h4');heading.textContent=title;section.append(heading,content);
  return section;
}
function renderExemplarPreview(mode,exemplar){
  const copy=exemplarUi[mode];
  const content=document.querySelector('#exemplar-preview-content');
  const applyButton=document.querySelector('#exemplar-apply');
  const previewButton=document.querySelector('#exemplar-preview-only');
  const status=document.querySelector('#exemplar-selection-status');
  content.replaceChildren();
  if(!exemplar){
    const empty=document.createElement('p');empty.className='exemplar-preview-empty';empty.textContent=copy.emptyPreview;
    content.append(empty);status.textContent='';applyButton.disabled=true;previewButton.disabled=true;applyButton.classList.remove('applied');return;
  }
  const detail=exemplarDetail(mode,exemplar.id);
  content.append(buildExemplarPreviewSection(copy.traits,buildExemplarTags(exemplar.tags,'exemplar-preview-tags')));
  const bestFor=document.createElement('p');bestFor.textContent=detail.bestFor;
  content.append(buildExemplarPreviewSection(copy.bestFor,bestFor));
  const comparison=document.createElement('div');comparison.className='exemplar-comparison';
  [[copy.original,detail.previewSource],[copy.preview,detail.previewResult]].forEach(([label,text])=>{
    const row=document.createElement('div');row.className='exemplar-comparison-row';
    const badge=document.createElement('span');badge.textContent=label;
    const paragraph=document.createElement('p');paragraph.textContent=text;
    row.append(badge,paragraph);comparison.append(row);
  });
  content.append(buildExemplarPreviewSection(copy.comparison,comparison));
  const notice=document.createElement('p');notice.className='exemplar-notice';notice.textContent=`ⓘ ${copy.notice}`;content.append(notice);
  const applied=exemplarState.applied[mode]===exemplar.id&&reference.value===exemplar.text;
  applyButton.disabled=false;previewButton.disabled=false;
  applyButton.textContent=applied?copy.applied:copy.apply;
  applyButton.classList.toggle('applied',applied);
  status.textContent=applied?copy.appliedStatus(exemplar.name):'';
  previewButton.textContent=copy.previewOnly;
  previewButton.onclick=()=>{status.textContent=copy.previewStatus(exemplar.name);};
  applyButton.onclick=()=>{
    if(reference.value.trim()&&reference.value!==exemplar.text&&!confirm(copy.confirm.replace('{name}',exemplar.name)))return;
    reference.value=exemplar.text;updateCount(reference,'#reference-count');
    if(selectedStyleProfileId){
      selectedStyleProfileId=null;selectedStyleReference='';styleProfileSelect.value='';
      document.querySelector('#style-profile-status').textContent=styleLibraryUi[workspaceMode].idle;
    }
    rememberExemplar(mode,exemplar.id);exemplarState.applied[mode]=exemplar.id;saveDraftFields();
    renderExemplarCatalog(mode);
  };
}
function renderExemplarCatalog(mode){
  const copy=exemplarUi[mode];
  const all=EXEMPLARS[mode]||[];
  const items=filteredExemplars(mode);
  const deck=document.querySelector('#exemplar-deck');
  const previous=document.querySelector('#exemplar-previous');
  const next=document.querySelector('#exemplar-next');
  const position=document.querySelector('#exemplar-position');
  document.querySelector('#exemplar-count').textContent=copy.count(items.length,all.length);
  if(!items.some(item=>item.id===exemplarState.selected[mode]))exemplarState.selected[mode]=items[0]?.id||null;
  const selectedIndex=items.findIndex(item=>item.id===exemplarState.selected[mode]);
  const selected=selectedIndex>=0?items[selectedIndex]:null;
  deck.replaceChildren();
  if(!selected){
    const empty=document.createElement('div');empty.className='exemplar-empty';
    const inner=document.createElement('div');const title=document.createElement('strong');title.textContent=copy.empty;
    const help=document.createElement('span');help.textContent=copy.emptyHelp;inner.append(title,help);empty.append(inner);deck.append(empty);
    previous.disabled=true;next.disabled=true;position.value='00 / 00';position.textContent='00 / 00';
    renderExemplarPreview(mode,null);return;
  }
  const tabs=document.createElement('div');tabs.className='exemplar-tab-list';
  items.forEach(exemplar=>{
    const tab=document.createElement('button');tab.type='button';tab.className='exemplar-author-tab';
    tab.classList.toggle('active',exemplar.id===selected.id);tab.setAttribute('role','option');
    tab.setAttribute('aria-selected',String(exemplar.id===selected.id));tab.textContent=exemplar.name;
    tab.onclick=()=>{exemplarState.selected[mode]=exemplar.id;renderExemplarCatalog(mode);};
    tabs.append(tab);
  });
  const sheet=document.createElement('article');sheet.className='exemplar-sheet';
  const heading=document.createElement('div');heading.className='exemplar-sheet-heading';
  const name=document.createElement('h4');name.textContent=selected.name;
  const favorite=document.createElement('button');favorite.type='button';favorite.className='exemplar-favorite';
  const isFavorite=exemplarIsFavorite(mode,selected.id);favorite.classList.toggle('active',isFavorite);
  favorite.textContent=isFavorite?'♥':'♡';favorite.setAttribute('aria-label',isFavorite?copy.removeFavorite(selected.name):copy.addFavorite(selected.name));
  favorite.onclick=()=>{toggleExemplarFavorite(mode,selected.id);renderExemplarCatalog(mode);};
  heading.append(name,favorite);
  const summary=document.createElement('p');summary.className='exemplar-sheet-summary';summary.textContent=exemplarDetail(mode,selected.id).summary;
  const note=document.createElement('p');note.className='exemplar-sheet-note';note.textContent=copy.selectHint;
  sheet.append(heading,buildExemplarTags(selected.tags,'exemplar-sheet-tags'),summary,note);
  deck.append(tabs,sheet);
  const canMove=items.length>1;previous.disabled=!canMove;next.disabled=!canMove;
  previous.querySelector('span:last-child').textContent=copy.previous;next.querySelector('span:first-child').textContent=copy.next;
  previous.onclick=()=>{if(canMove){exemplarState.selected[mode]=items[(selectedIndex-1+items.length)%items.length].id;renderExemplarCatalog(mode);}};
  next.onclick=()=>{if(canMove){exemplarState.selected[mode]=items[(selectedIndex+1)%items.length].id;renderExemplarCatalog(mode);}};
  const positionText=`${String(selectedIndex+1).padStart(2,'0')} / ${String(items.length).padStart(2,'0')}`;
  position.value=positionText;position.textContent=positionText;
  renderExemplarPreview(mode,selected);
}
function renderExemplars(mode=workspaceMode){
  const container=document.querySelector('#exemplar-library');
  if(!container)return;
  const exemplars=EXEMPLARS[mode];
  if(!exemplars||!exemplars.length){container.hidden=true;return;}
  const copy=exemplarUi[mode];
  container.querySelector('.exemplar-copy .eyebrow').textContent=copy.eyebrow;
  container.querySelector('#exemplar-title').textContent=copy.heading;
  container.querySelector('#exemplar-help').textContent=copy.body;
  container.querySelector('#exemplar-index-title').textContent=copy.indexTitle;
  container.querySelector('#exemplar-deck-title').textContent=copy.deckTitle;
  container.querySelector('#exemplar-preview-title').textContent=copy.previewTitle;
  const search=container.querySelector('#exemplar-search');search.placeholder=copy.search;
  search.setAttribute('aria-label',copy.searchLabel);search.value=exemplarState.query[mode];
  search.oninput=()=>{exemplarState.query[mode]=search.value;renderExemplarCatalog(mode);};
  const filters=container.querySelectorAll('[data-exemplar-filter]');
  filters.forEach(button=>{
    const filter=button.dataset.exemplarFilter;button.textContent=copy.filters[filter];
    button.classList.toggle('active',exemplarState.filter[mode]===filter);
    button.setAttribute('aria-pressed',String(exemplarState.filter[mode]===filter));
    button.onclick=()=>{exemplarState.filter[mode]=filter;filters.forEach(item=>item.classList.toggle('active',item===button));renderExemplarCatalog(mode);};
  });
  container.querySelector('.exemplar-index-label').textContent=copy.genreTitle;
  container.querySelectorAll('.exemplar-genres button').forEach((button,index)=>button.textContent=copy.genres[index]);
  renderExemplarCatalog(mode);
  container.hidden=false;
}

const exemplarUi={
  zh:{eyebrow:'STYLE EXEMPLARS · 風格模範',heading:'快速套用作家風格',body:'先選取作家查看風格試讀，再決定是否套用至參考文字；搜尋、收藏與最近使用方便日後擴充。',search:'搜尋作家、流派或風格特色……',searchLabel:'搜尋作家、流派或風格特色',indexTitle:'分類索引',deckTitle:'作家稿紙卡匣',previewTitle:'風格試讀',filters:{all:'華文文學',recent:'最近使用',favorites:'我的收藏'},genreTitle:'文學類型',genres:['小說','散文','詩歌'],count:(shown,total)=>shown===total?`共 ${total} 位作家`:`顯示 ${shown} / ${total} 位`,previous:'上一位',next:'下一位',traits:'風格特色',bestFor:'適用文本',comparison:'試寫對照',original:'原文',preview:'預覽',notice:'參考作品中的風格特徵，不代表作者本人創作。',apply:'套用此風格',applied:'已套用',previewOnly:'僅預覽',selectHint:'選取只會更新試讀，不會修改你的參考文字。',previewStatus:name=>`正在預覽【${name}】，尚未套用。`,appliedStatus:name=>`已將【${name}】套用至風格參考文字。`,empty:'沒有符合條件的作家',emptyHelp:'可清除搜尋，或切換至其他分類。',emptyPreview:'選取一位作家後，這裡會顯示風格試讀。',addFavorite:name=>`收藏${name}`,removeFavorite:name=>`取消收藏${name}`,confirm:'參考文字已有內容，是否以【{name}】風格模範取代？'},
  en:{eyebrow:'STYLE EXEMPLARS',heading:'Quick-apply writer styles',body:'Select a writer to preview the style before applying it to your reference. Search, favourites and recents keep the catalog ready to grow.',search:'Search writers, movements or style traits…',searchLabel:'Search writers, movements or style traits',indexTitle:'Catalog index',deckTitle:'Writer manuscript cards',previewTitle:'Style preview',filters:{all:'English literature',recent:'Recently used',favorites:'Favourites'},genreTitle:'Literary form',genres:['Fiction','Essays','Poetry'],count:(shown,total)=>shown===total?`${total} writers`:`Showing ${shown} of ${total}`,previous:'Previous',next:'Next',traits:'Style traits',bestFor:'Best suited to',comparison:'Sample comparison',original:'Source',preview:'Preview',notice:'This references traits found in published work; it is not writing by the author.',apply:'Apply this style',applied:'Applied',previewOnly:'Preview only',selectHint:'Selecting a card updates the preview without changing your reference text.',previewStatus:name=>`Previewing ${name}; the style has not been applied.`,appliedStatus:name=>`${name} has been applied to the style reference.`,empty:'No matching writers',emptyHelp:'Clear the search or choose another category.',emptyPreview:'Select a writer to see a style preview here.',addFavorite:name=>`Add ${name} to favourites`,removeFavorite:name=>`Remove ${name} from favourites`,confirm:'Reference text already has content. Replace it with the {name} style exemplar?'}
};
reference.addEventListener('input',()=>{
  const appliedId=exemplarState.applied[workspaceMode];
  const exemplar=EXEMPLARS[workspaceMode]?.find(item=>item.id===appliedId);
  if(exemplar&&reference.value!==exemplar.text){
    exemplarState.applied[workspaceMode]=null;
    const container=document.querySelector('#exemplar-library');
    if(container&&!container.hidden)renderExemplarCatalog(workspaceMode);
  }
});

function escapeHtml(text){const div=document.createElement('div');div.textContent=text;return div.innerHTML;}
let _highlightFindings=null;
function syncHighlightLayer(text,findings){
  const backdrop=document.querySelector('.highlight-backdrop');
  if(!backdrop)return;
  if(!findings||!findings.length){backdrop.innerHTML='';_highlightFindings=null;return;}
  _highlightFindings=findings;
  const sorted=[...findings].filter(f=>f.start_char!==undefined&&f.end_char!==undefined&&f.start_char<f.end_char).sort((a,b)=>a.start_char-b.start_char);
  if(!sorted.length){backdrop.innerHTML='';return;}
  let html='';let pos=0;
  for(const f of sorted){
    if(f.start_char<pos)continue;
    html+=escapeHtml(text.slice(pos,f.start_char));
    const cls=f.type==='AI_TEMPLATE'?'hl-AI_TEMPLATE':f.type==='LACKING_EXAMPLE'?'hl-LACKING_EXAMPLE':'hl-NEEDS_IMPROVEMENT';
    html+=`<mark class="${cls}">${escapeHtml(text.slice(f.start_char,f.end_char))}</mark>`;
    pos=f.end_char;
  }
  html+=escapeHtml(text.slice(pos));
  backdrop.innerHTML=html;
}

function showError(message){statusBox.textContent=message;statusBox.className='status error';}
function formatLogTime(value){const date=new Date(value);return Number.isNaN(date.getTime())?'—':date.toLocaleTimeString(workspaceMode==='en'?'en-GB':'zh-Hant',{hour12:false});}
function renderOperationLogs(logs,summary){
  operationLog.replaceChildren();
  operationSummary.textContent=summary;
  if(!logs.length){const empty=document.createElement('p');empty.className='log-empty';empty.textContent=workspaceMode==='en'?'No operation information is available.':'沒有可顯示的運作資訊。';operationLog.append(empty);return;}

  // 全部展開/收起按鈕（僅在有任何中途稿時顯示）
  const hasAnyArticle = logs.some(function(item){return item.intermediate_article || item.intermediate_article_preview;});
  if(hasAnyArticle){
    var toggleAll=document.createElement('button');
    toggleAll.className='log-toggle-all';
    toggleAll.textContent=workspaceMode==='en'?'Expand All':'全部展開';
    toggleAll.addEventListener('click',function(){
      var expanding = toggleAll.dataset.expanded !== '1';
      toggleAll.dataset.expanded = expanding ? '1' : '0';
      toggleAll.textContent = expanding
        ? (workspaceMode==='en'?'Collapse All':'全部收起')
        : (workspaceMode==='en'?'Expand All':'全部展開');
      operationLog.querySelectorAll('.log-article-body').forEach(function(body){body.hidden = !expanding;});
      operationLog.querySelectorAll('.log-toggle-arrow').forEach(function(arrow){arrow.textContent = expanding ? '▼' : '▶';});
    });
    operationLog.append(toggleAll);
  }

  logs.forEach(function(item){
    var hasArticle = !!(item.intermediate_article || item.intermediate_article_preview);
    var wrapper = document.createElement('div');
    wrapper.className = 'log-entry' + (hasArticle ? ' has-article' : '');

    var row = document.createElement('div');
    row.className = 'log-row ' + (item.level||'info');

    var values = [formatLogTime(item.timestamp), item.stage, item.api_status, (item.duration_ms + ' ms'), String(item.retry||0), item.message];
    values.forEach(function(value, idx){
      var cell = document.createElement('span');
      cell.className = 'log-cell';
      if(idx === 0 && hasArticle){
        var arrow = document.createElement('span');
        arrow.className = 'log-toggle-arrow';
        arrow.textContent = '▶';  // ▶
        cell.append(arrow);
      }
      cell.append(document.createTextNode(value));
      row.append(cell);
    });

    wrapper.append(row);

    if(hasArticle){
      row.style.cursor = 'pointer';
      var articleText = item.intermediate_article || item.intermediate_article_preview || '';
      row.addEventListener('click', function(e){
        // 不攔截文字選取操作
        if(window.getSelection().toString()) return;
        var body = row.nextElementSibling;
        if(body && body.classList.contains('log-article-body')){
          var hidden = !body.hidden;
          body.hidden = hidden;
          var arrowEl = row.querySelector('.log-toggle-arrow');
          if(arrowEl) arrowEl.textContent = hidden ? '▶' : '▼';
        }
      });

      var articleBody = document.createElement('div');
      articleBody.className = 'log-article-body';
      articleBody.hidden = true;
      var pre = document.createElement('pre');
      pre.className = 'log-article-content';
      pre.textContent = articleText;
      articleBody.append(pre);
      wrapper.append(articleBody);
    }

    operationLog.append(wrapper);
  });
}
function showPendingLog(){const english=workspaceMode==='en';generationWait.hidden=false;renderOperationLogs([{timestamp:new Date().toISOString(),stage:english?'Submit task':'提交任務',api_status:english?'WAITING':'等待回應',duration_ms:0,retry:0,level:'info',message:ui[workspaceMode].waiting}],english?'Running':'執行中');}
function ngramCounts(text,size=3){const normalized=text.replace(/\s+/g,' ').trim();const counts=new Map();if(normalized.length<size){if(normalized)counts.set(normalized,1);return counts;}for(let index=0;index<=normalized.length-size;index+=1){const gram=normalized.slice(index,index+size);counts.set(gram,(counts.get(gram)||0)+1);}return counts;}
function calculateEditRatio(original,current){if(original===current)return 0;if(!original)return current?100:0;const left=ngramCounts(original);const right=ngramCounts(current);let leftTotal=0;let rightTotal=0;let overlap=0;left.forEach((count,gram)=>{leftTotal+=count;overlap+=Math.min(count,right.get(gram)||0);});right.forEach(count=>rightTotal+=count);if(leftTotal+rightTotal===0)return original===current?0:100;return Math.round((1-(2*overlap)/(leftTotal+rightTotal))*1000)/10;}
function updateHumanEditRatio(){const ratio=calculateEditRatio(initialRewrittenArticle,rewrittenArticle.value);document.querySelector('#human-edit-rate').textContent=`${ratio}%`;}
let _highlightSyncTimer=null;
rewrittenArticle.addEventListener('input',()=>{clearTimeout(editRatioTimer);editRatioTimer=setTimeout(updateHumanEditRatio,120);clearTimeout(_highlightSyncTimer);_highlightSyncTimer=setTimeout(()=>{if(_highlightFindings)syncHighlightLayer(rewrittenArticle.value,_highlightFindings);},300);});
rewrittenArticle.addEventListener('scroll',()=>{const bd=document.querySelector('.highlight-backdrop');if(bd)bd.scrollTop=rewrittenArticle.scrollTop;});
function renderQualityMetrics(metrics){
  lastQualityMetrics=metrics;
  const percentage=value=>value===null||value===undefined?(workspaceMode==='en'?'Not assessed':'未評估'):`${value}%`;
  document.querySelector('#fact-rate').textContent=percentage(metrics.fact_preservation_rate);
  document.querySelector('#style-rate').textContent=percentage(metrics.style_similarity);
  document.querySelector('#genre-rate').textContent=percentage(metrics.genre_consistency);
  document.querySelector('#genre-detail').textContent=(metrics.source_genre&&metrics.rewritten_genre)?`${metrics.source_genre} → ${metrics.rewritten_genre}`:processingUi[workspaceMode].genreUnknown;
  document.querySelector('#length-retention-rate').textContent=metrics.length_retention_rate===null||metrics.length_retention_rate===undefined?(workspaceMode==='en'?'Cross-language':'跨語言不適用'):`${metrics.length_retention_rate}%`;
  document.querySelector('#information-completeness-rate').textContent=percentage(metrics.information_completeness);
  document.querySelector('#summary-warning-status').textContent=metrics.summary_compression_warning?(workspaceMode==='en'?'Warning':'有'):(workspaceMode==='en'?'Clear':'無');
  document.querySelector('#summary-warning-detail').textContent=metrics.summary_compression_warning?(workspaceMode==='en'?'Possible summary or over-compression':'可能摘要化或過度濃縮'):(workspaceMode==='en'?'No summary signal found':'未發現摘要化訊號');
  document.querySelector('#distribution-difference').textContent=`${metrics.sentence_paragraph_distribution_difference}%`;
  const repetition=metrics.repeated_sentence_pattern_warnings||[];
  document.querySelector('#repetition-warning-count').textContent=String(repetition.length);
  document.querySelector('#repetition-warning-detail').textContent=repetition.length?repetition.join(' '):(workspaceMode==='en'?'No clear repetition found':'未發現明顯重複');
  document.querySelector('#template-count').textContent=String(metrics.vague_assertion_template_sentence_count);
  const aiPatterns=metrics.ai_pattern_warnings||[];
  document.querySelector('#ai-pattern-warning-count').textContent=String(aiPatterns.length);
  document.querySelector('#ai-pattern-warning-detail').textContent=aiPatterns.length?aiPatterns.join(' '):(workspaceMode==='en'?'No listed AI pattern found':'未發現所列 AI 模板特徵');
  document.querySelector('#human-edit-rate').textContent='0%';
  const notes=document.querySelector('#evaluation-notes');
  const burstiness=typeof metrics.burstiness_score==='number'?Math.round(metrics.burstiness_score*100):null;
  const extraLines=[];
  if(burstiness!==null)extraLines.push(workspaceMode==='en'?`Burstiness: ${burstiness}% (≥25% is typical of human writing)`:`句長爆發度：${burstiness}%（人類寫作通常 ≥ 25%）`);
  if(metrics.detection_evasion_applied)extraLines.push(workspaceMode==='en'?'Detection evasion was applied to this article.':'已對此文章套用偵測規避。');
  if(metrics.pipeline_status==='partial'||metrics.pipeline_status==='failed'){
    const hops=metrics.completed_hops||0;
    const reason=metrics.fallback_reason||'';
    extraLines.push(workspaceMode==='en'
      ?`⚠️ Translation chain incomplete (${hops}/3 hops). Showing fast-reproduce draft. Reason: ${reason}`
      :`⚠️ 翻譯鏈未完整完成（${hops}/3 跳），以下為快速復現初稿。原因：${reason}`);
  }
  if(metrics.detection_evasion_changes&&metrics.detection_evasion_changes.length)extraLines.push((workspaceMode==='en'?'Evasion edits: ':'規避編輯：')+metrics.detection_evasion_changes.join(workspaceMode==='en'?'; ':'；'));
  notes.replaceChildren(...[...extraLines.map(line=>{const li=document.createElement('li');li.textContent=line;return li;}),...(metrics.evaluation_notes||[]).map(item=>{const li=document.createElement('li');li.textContent=item;return li;})]);
  renderAuditFindings(metrics.audit_findings || []);
}
function formatProfileValue(value,empty){
  if(value===null||value===undefined||value==='')return empty;
  if(Array.isArray(value))return value.length?value.map(item=>formatProfileValue(item,empty)).join(workspaceMode==='en'?', ':'、'):empty;
  if(typeof value==='object'){const entries=Object.entries(value);return entries.length?entries.map(([key,item])=>`${key}: ${formatProfileValue(item,empty)}`).join(workspaceMode==='en'?'; ':'；'):empty;}
  return String(value);
}
function renderStyleProfile(profile){
  lastStyleProfile=profile;
  const container=document.querySelector('#profile-cards');const config=profileUi[workspaceMode];const orderedKeys=Object.keys(config.fields);const extraKeys=Object.keys(profile||{}).filter(key=>!orderedKeys.includes(key));
  container.replaceChildren(...[...orderedKeys,...extraKeys].filter(key=>Object.prototype.hasOwnProperty.call(profile||{},key)).map(key=>{const card=document.createElement('article');card.className=`profile-card ${['sentence_length_distribution','repetition_jump_supplement_habits'].includes(key)?'wide':''}`.trim();const label=document.createElement('span');label.textContent=config.fields[key]||key;const value=document.createElement('p');value.textContent=formatProfileValue(profile[key],config.empty);card.append(label,value);return card;}));
}
function renderAuditFindings(findings){
  const panel = document.querySelector('#audit-panel');
  const list = document.querySelector('#audit-findings-list');
  if (!findings || !findings.length) {
    panel.hidden = true;
    return;
  }
  const labels = auditTypeLabels[workspaceMode];
  const heading = document.querySelector('#audit-title');
  const headingSmall = document.querySelector('.audit-heading small');
  if (workspaceMode === 'en') {
    heading.textContent = 'AI Audit · Suggestions';
    headingSmall.textContent = 'Click any item to locate the sentence in the article. These are AI suggestions for reference only.';
  } else {
    heading.textContent = 'AI 審查 · 建議手動修改';
    headingSmall.textContent = '點擊任一項目即可在文章中定位該句子。這些是 AI 審查建議，僅供參考。';
  }
  list.replaceChildren(...findings.map((finding, idx) => {
    const li = document.createElement('li');
    li.className = 'audit-finding-item';
    const typeSpan = document.createElement('span');
    typeSpan.className = `audit-finding-type ${finding.type === 'AI_TEMPLATE' ? 'ai-template' : finding.type === 'LACKING_EXAMPLE' ? 'lacking-example' : 'needs-improvement'}`;
    typeSpan.textContent = labels[finding.type] || finding.type;
    const sentenceP = document.createElement('p');
    sentenceP.className = 'audit-finding-sentence';
    sentenceP.textContent = finding.sentence;
    li.append(typeSpan, sentenceP);
    if (finding.suggestion) {
      const suggestionP = document.createElement('p');
      suggestionP.className = 'audit-finding-suggestion';
      suggestionP.textContent = finding.suggestion;
      li.append(suggestionP);
    }
    li.addEventListener('click', () => {
      const textarea = document.querySelector('#rewritten-article');
      if (textarea && finding.start_char !== undefined && finding.end_char !== undefined) {
        textarea.focus();
        textarea.setSelectionRange(finding.start_char, finding.end_char);
        // Scroll the textarea to show the selection
        const lineHeight = parseInt(getComputedStyle(textarea).lineHeight) || 30;
        const textBefore = textarea.value.substring(0, finding.start_char);
        const lines = textBefore.split('\n').length;
        textarea.scrollTop = Math.max(0, (lines - 3) * lineHeight);
      }
    });
    li.title = workspaceMode === 'en' ? 'Click to locate in article' : '點擊在文章中定位';
    return li;
  }));
  panel.hidden = false;
  syncHighlightLayer(rewrittenArticle.value, findings);
}
function renderResult(data){
  if(data.parameters.workspace_mode&&data.parameters.workspace_mode!==workspaceMode)applyWorkspaceMode(data.parameters.workspace_mode);
  generationWait.hidden=true;
  initialRewrittenArticle=data.rewritten_article;
  rewrittenArticle.value=data.rewritten_article;
  renderQualityMetrics(data.quality_metrics);
  const labels=workspaceMode==='en'?englishLanguageLabels:languageLabels;
  const modeLabel=processingUi[workspaceMode][data.parameters.processing_mode]||processingUi[workspaceMode].standard_reproduce;document.querySelector('#parameters').textContent=workspaceMode==='en'?`[${processingUi.en.parameter}: ${modeLabel}] | [Output: ${labels[data.parameters.output_language]||data.parameters.output_language}] | [Temperature: ${data.parameters.temperature}%] | [Error injection: ${data.parameters.error_injection}%] | [Grammar swapping: ${data.parameters.grammar_swapping}%] | [Logic humanisation: ${data.parameters.logic_humanization}%] | [Noun humanisation: ${data.parameters.noun_humanization}%]`:`[${processingUi.zh.parameter}: ${modeLabel}] | [輸出語言: ${labels[data.parameters.output_language]||data.parameters.output_language}] | [溫度: ${data.parameters.temperature}%] | [錯誤注入: ${data.parameters.error_injection}%] | [語法調換: ${data.parameters.grammar_swapping}%] | [邏輯擬人: ${data.parameters.logic_humanization}%] | [擬人名詞: ${data.parameters.noun_humanization}%]`;
  const report=document.querySelector('#report');report.replaceChildren(...data.style_consistency_report.map(item=>{const li=document.createElement('li');li.textContent=item;return li;}));
  renderStyleProfile(data.style_profile);
  const warnings=document.querySelector('#warnings');warnings.hidden=!data.warnings.length;warnings.textContent=data.warnings.join('\n');
  const totalDuration=data.operation_logs.reduce((total,item)=>total+Number(item.duration_ms||0),0);
  renderOperationLogs(data.operation_logs,workspaceMode==='en'?`Complete · ${totalDuration} ms · ${data.warnings.length} warning(s)`:`已完成 · ${totalDuration} ms · ${data.warnings.length} 項警告`);
  result.hidden=false;loadStyleProfiles(workspaceMode);result.scrollIntoView({behavior:'smooth',block:'start'});
}

const activeJobStorageKey='style-imprint-active-rewrite-job';
const API_KEY_STORAGE = 'style-imprint-api-key';
let userApiKey = '';

(function initApiKey(){
  try { userApiKey = sessionStorage.getItem(API_KEY_STORAGE) || ''; } catch(_) { userApiKey = ''; }
  if (userApiKey) updateApiBadgeState();
})();

function updateApiBadgeState() {
  const badge = document.querySelector('#api-badge');
  const copy = pageChrome[workspaceMode];
  if (userApiKey) {
    badge.classList.add('user-key');
    badge.classList.add('ready');
    document.querySelector('#api-label').textContent = copy.apiReady;
  } else {
    badge.classList.remove('user-key');
    if (!badge.classList.contains('ready')) {
      document.querySelector('#api-label').textContent = copy.apiWaiting;
    } else {
      document.querySelector('#api-label').textContent = copy.apiReady;
    }
  }
}

function toggleApiKeyPanel() {
  const panel = document.querySelector('#api-key-panel');
  const input = document.querySelector('#api-key-input');
  if (panel.hidden) {
    panel.hidden = false;
    if (userApiKey) input.value = userApiKey;
    input.focus();
  } else {
    panel.hidden = true;
  }
}

function applyApiKey() {
  const input = document.querySelector('#api-key-input');
  const key = input.value.trim();
  userApiKey = key;
  try {
    if (key) sessionStorage.setItem(API_KEY_STORAGE, key);
    else sessionStorage.removeItem(API_KEY_STORAGE);
  } catch(_) {}
  updateApiBadgeState();
  document.querySelector('#api-key-panel').hidden = true;
  const copy = pageChrome[workspaceMode];
  if (key) {
    document.querySelector('#api-label').textContent = copy.apiReady;
  } else if (!document.querySelector('#api-badge').classList.contains('ready')) {
    document.querySelector('#api-label').textContent = copy.apiWaiting;
  }
}

function clearApiKey() {
  document.querySelector('#api-key-input').value = '';
  userApiKey = '';
  try { sessionStorage.removeItem(API_KEY_STORAGE); } catch(_) {}
  updateApiBadgeState();
  document.querySelector('#api-key-panel').hidden = true;
  const copy = pageChrome[workspaceMode];
  const badge = document.querySelector('#api-badge');
  if (!badge.classList.contains('ready')) {
    document.querySelector('#api-label').textContent = copy.apiWaiting;
  } else {
    document.querySelector('#api-label').textContent = copy.apiReady;
  }
}

document.querySelector('#api-badge').addEventListener('click', toggleApiKeyPanel);
document.querySelector('#api-key-apply').addEventListener('click', applyApiKey);
document.querySelector('#api-key-input').addEventListener('keydown', function(e) {
  if (e.key === 'Enter') { e.preventDefault(); applyApiKey(); }
  if (e.key === 'Escape') { document.querySelector('#api-key-panel').hidden = true; }
});
document.querySelector('#api-key-toggle-view').addEventListener('click', function() {
  const input = document.querySelector('#api-key-input');
  const btn = document.querySelector('#api-key-toggle-view');
  if (input.type === 'password') {
    input.type = 'text';
    btn.textContent = '🙈';
  } else {
    input.type = 'password';
    btn.textContent = '👁';
  }
});

const pollDelay=milliseconds=>new Promise(resolve=>setTimeout(resolve,milliseconds));
function setRewriteBusy(busy){
  generationWait.hidden=!busy;submitButton.disabled=busy;apiTestButton.disabled=busy;zhipuTestButton.disabled=busy;siliconflowTestButton.disabled=busy;volcengineTestButton.disabled=busy;styleProfileSelect.disabled=busy;refreshStyleProfiles.disabled=busy;rewrittenArticle.readOnly=busy;Object.values(versionButtons).forEach(button=>button.disabled=busy);submitButton.querySelector('span').textContent=busy?ui[workspaceMode].working:ui[workspaceMode].submit;
}
function rememberActiveJob(jobId){try{localStorage.setItem(activeJobStorageKey,jobId);}catch(_error){}}
function clearActiveJob(){try{localStorage.removeItem(activeJobStorageKey);}catch(_error){}}
function readActiveJob(){try{return localStorage.getItem(activeJobStorageKey);}catch(_error){return null;}}
async function readJsonResponse(response){try{return await response.json();}catch(_error){return {};}}
function apiError(data,fallback){const detail=data.detail;if(detail&&typeof detail==='object')return detail.message||fallback;return detail||fallback;}
let lastOperationLogs=[];
async function monitorRewriteJob(jobId){
  while(true){
    let response;
    try{response=await fetch(`/api/rewrite/jobs/${encodeURIComponent(jobId)}`,{cache:'no-store'});}catch(_error){statusBox.textContent=workspaceMode==='en'?'Connection interrupted. The server job is still running; reconnecting…':'連線暫時中斷，後端工作仍會繼續；正在重新連接…';await pollDelay(2500);continue;}
    const data=await readJsonResponse(response);
    if(!response.ok){clearActiveJob();throw new Error(apiError(data,workspaceMode==='en'?'Unable to read the rewrite job.':'無法讀取重寫工作。'));}
    if(data.workspace_mode&&data.workspace_mode!==workspaceMode)applyWorkspaceMode(data.workspace_mode);
    if(Array.isArray(data.operation_logs)&&data.operation_logs.length){lastOperationLogs=data.operation_logs;renderOperationLogs(data.operation_logs,workspaceMode==='en'?'Running in background':'後端背景執行中');}
    if(data.status==='running'&&typeof data.partial_output==='string'&&data.partial_output){
      result.hidden=false;
      rewrittenArticle.value=data.partial_output;
      statusBox.textContent=workspaceMode==='en'?'Receiving the rewritten draft…':'正在接收重寫初稿…';
    }
    if(data.status==='completed'&&data.result){clearActiveJob();clearDraftFields();renderResult(data.result);statusBox.textContent=workspaceMode==='en'?`Complete and saved as local record #${data.result.record_id}.`:`已完成並儲存為本機記錄 #${data.result.record_id}。`;return;}
    if(data.status==='failed'){clearActiveJob();throw new Error(data.error||(workspaceMode==='en'?'The rewrite job failed.':'重寫工作失敗。'));}
    if(!data.partial_output)statusBox.textContent=workspaceMode==='en'?'The rewrite is running in the background. You may refresh this page.':'重寫正在後端執行；你可以安全地重新整理此頁。';
    await pollDelay(2000);
  }
}
function requestPayload(){return {workspace_mode:workspaceMode,processing_mode:processingMode.value,article_to_rewrite:article.value,style_reference_text:reference.value,style_profile_id:selectedStyleProfileId,author_context:authorContext.value,output_language:document.querySelector('#output-language').value,temperature:Number(document.querySelector('#temperature').value),error_injection:Number(document.querySelector('#error').value),grammar_swapping:Number(document.querySelector('#grammar').value),logic_humanization:Number(document.querySelector('#logic').value),noun_humanization:Number(document.querySelector('#noun').value),ownership_confirmed:document.querySelector('#ownership').checked,api_key:userApiKey||undefined};}
async function reportJobFailure(error){generationWait.hidden=true;const failLog=lastOperationLogs.length?lastOperationLogs:[{timestamp:new Date().toISOString(),stage:workspaceMode==='en'?'Background job':'背景工作',api_status:'FAILED',duration_ms:0,retry:0,level:'error',message:error.message}];renderOperationLogs(failLog,workspaceMode==='en'?'Failed':'執行失敗');showError(error.message);}
form.addEventListener('submit',async event=>{
  event.preventDefault();statusBox.className='status';if(!form.reportValidity())return;
  document.querySelector('#audit-panel').hidden = true;
  _highlightFindings = null;
  const backdrop = document.querySelector('.highlight-backdrop');
  if (backdrop) backdrop.innerHTML = '';
  showPendingLog();setRewriteBusy(true);const _pm=processingMode.value;const _pui=processingUi[workspaceMode];statusBox.textContent=_pm==='turbo'?_pui.turboStatus:_pm==='fast_reproduce'?_pui.fastStatus:_pm==='standard_reproduce'?_pui.standardReproduceStatus:_pm==='test_mode_1'?_pui.testMode1Status:_pm==='test_mode_2'?_pui.testMode2Status:_pm==='brute_force'?_pui.bruteForceStatus:ui[workspaceMode].statusWorking;
  try{
    const response=await fetch('/api/rewrite/jobs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(requestPayload())});
    const data=await readJsonResponse(response);if(!response.ok)throw new Error(apiError(data,workspaceMode==='en'?'Unable to start the rewrite job.':'無法啟動重寫工作。'));
    rememberActiveJob(data.job_id);await monitorRewriteJob(data.job_id);
  }catch(error){await reportJobFailure(error);}finally{setRewriteBusy(false);}
});
document.querySelector('#copy-button').addEventListener('click',async()=>{await navigator.clipboard.writeText(rewrittenArticle.value);document.querySelector('#copy-button').textContent=ui[workspaceMode].copied;setTimeout(()=>document.querySelector('#copy-button').textContent=ui[workspaceMode].copy,1400);});
apiTestButton.addEventListener('click',async()=>{
  const testedMode=workspaceMode;apiTestButton.disabled=true;apiTestButton.textContent=ui[testedMode].apiTesting;
  try{
    const response=await fetch('/api/deepseek/test',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({workspace_mode:testedMode,api_key:userApiKey||undefined})});
    const data=await readJsonResponse(response);if(!response.ok)throw new Error(apiError(data,testedMode==='en'?'DeepSeek connection test failed.':'DeepSeek 連線測試失敗。'));
    renderOperationLogs([{timestamp:new Date().toISOString(),stage:testedMode==='en'?'Connection test':'連線測試',api_status:'HTTP 200',duration_ms:data.duration_ms,retry:0,level:'info',message:data.message}],testedMode==='en'?`Connected · ${data.duration_ms} ms`:`連線正常 · ${data.duration_ms} ms`);
  }catch(error){renderOperationLogs([{timestamp:new Date().toISOString(),stage:testedMode==='en'?'Connection test':'連線測試',api_status:'FAILED',duration_ms:0,retry:0,level:'error',message:error.message}],testedMode==='en'?'Connection failed':'連線失敗');}
  finally{apiTestButton.disabled=false;apiTestButton.textContent=ui[workspaceMode].apiTest;}
});
zhipuTestButton.addEventListener('click',async()=>{
  const testedMode=workspaceMode;zhipuTestButton.disabled=true;zhipuTestButton.textContent=ui[testedMode].zhipuTesting;
  try{
    const response=await fetch('/api/zhipu/test',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({workspace_mode:testedMode})});
    const data=await readJsonResponse(response);if(!response.ok)throw new Error(apiError(data,testedMode==='en'?'GLM connection test failed.':'GLM 連線測試失敗。'));
    renderOperationLogs([{timestamp:new Date().toISOString(),stage:testedMode==='en'?'GLM connection test':'GLM 連線測試',api_status:'HTTP 200',duration_ms:data.duration_ms,retry:0,level:'info',message:data.message}],testedMode==='en'?`Connected · ${data.duration_ms} ms`:`連線正常 · ${data.duration_ms} ms`);
  }catch(error){renderOperationLogs([{timestamp:new Date().toISOString(),stage:testedMode==='en'?'GLM connection test':'GLM 連線測試',api_status:'FAILED',duration_ms:0,retry:0,level:'error',message:error.message}],testedMode==='en'?'Connection failed':'連線失敗');}
  finally{zhipuTestButton.disabled=false;zhipuTestButton.textContent=ui[workspaceMode].zhipuTest;}
});
siliconflowTestButton.addEventListener('click',async()=>{
  const testedMode=workspaceMode;siliconflowTestButton.disabled=true;siliconflowTestButton.textContent=ui[testedMode].siliconflowTesting;
  try{
    const response=await fetch('/api/siliconflow/test',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({workspace_mode:testedMode})});
    const data=await readJsonResponse(response);if(!response.ok)throw new Error(apiError(data,testedMode==='en'?'SiliconFlow connection test failed.':'SiliconFlow 連線測試失敗。'));
    renderOperationLogs([{timestamp:new Date().toISOString(),stage:testedMode==='en'?'SiliconFlow connection test':'SiliconFlow 連線測試',api_status:'HTTP 200',duration_ms:data.duration_ms,retry:0,level:'info',message:data.message}],testedMode==='en'?`Connected · ${data.duration_ms} ms`:`連線正常 · ${data.duration_ms} ms`);
  }catch(error){renderOperationLogs([{timestamp:new Date().toISOString(),stage:testedMode==='en'?'SiliconFlow connection test':'SiliconFlow 連線測試',api_status:'FAILED',duration_ms:0,retry:0,level:'error',message:error.message}],testedMode==='en'?'Connection failed':'連線失敗');}
  finally{siliconflowTestButton.disabled=false;siliconflowTestButton.textContent=ui[workspaceMode].siliconflowTest;}
});
volcengineTestButton.addEventListener('click',async()=>{
  const testedMode=workspaceMode;volcengineTestButton.disabled=true;volcengineTestButton.textContent=ui[testedMode].volcengineTesting;
  try{
    const response=await fetch('/api/volcengine/test',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({workspace_mode:testedMode})});
    const data=await readJsonResponse(response);if(!response.ok)throw new Error(apiError(data,testedMode==='en'?'Doubao connection test failed.':'豆包連線測試失敗。'));
    renderOperationLogs([{timestamp:new Date().toISOString(),stage:testedMode==='en'?'Doubao connection test':'豆包連線測試',api_status:'HTTP 200',duration_ms:data.duration_ms,retry:0,level:'info',message:data.message}],testedMode==='en'?`Connected · ${data.duration_ms} ms`:`連線正常 · ${data.duration_ms} ms`);
  }catch(error){renderOperationLogs([{timestamp:new Date().toISOString(),stage:testedMode==='en'?'Doubao connection test':'豆包連線測試',api_status:'FAILED',duration_ms:0,retry:0,level:'error',message:error.message}],testedMode==='en'?'Connection failed':'連線失敗');}
  finally{volcengineTestButton.disabled=false;volcengineTestButton.textContent=ui[workspaceMode].volcengineTest;}
});
const initialQuery=new URLSearchParams(window.location.search);const initialMode=initialQuery.get('workspace_mode')==='en'?'en':'zh';applyWorkspaceMode(initialMode);updateAuthorContextStyling();restoreDraftFields();const requestedProfileId=Number(initialQuery.get('style_profile_id'))||null;if(requestedProfileId){selectStyleProfile(requestedProfileId).catch(error=>showError(error.message));}
const resumedJobId=readActiveJob();
if(resumedJobId){showPendingLog();setRewriteBusy(true);statusBox.textContent='正在重新連接未完成的重寫工作…';monitorRewriteJob(resumedJobId).catch(reportJobFailure).finally(()=>setRewriteBusy(false));}

function toggleGuide(){
  const overlay=document.querySelector('#guide-overlay');
  const body=document.querySelector('#guide-body');
  if(overlay.hidden){
    body.innerHTML=GUIDE[workspaceMode];
    overlay.hidden=false;
    overlay.focus();
    document.body.style.overflow='hidden';
  }else{
    overlay.hidden=true;
    document.body.style.overflow='';
  }
}
