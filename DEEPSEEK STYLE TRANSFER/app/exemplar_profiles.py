"""
Pre-computed style profiles for the built-in exemplar writers.

When a user selects an exemplar card and submits a rewrite, the reference
text is matched against the exemplar texts here.  If it matches exactly, the
pre-computed style profile is used and the style-analysis API call is skipped
entirely — saving ~10-30 seconds.

To regenerate (e.g. after prompt changes), run::

    python -m app.exemplar_profiles

Profiles are stored as JSON in ``app/exemplar_profiles_data.py`` (separate
from this module so the data file can be overwritten without touching code).
"""

from __future__ import annotations

from typing import Any

# Mirror of the exemplars in app.js EXEMPLARS constant.
# Keys are (workspace_mode, exemplar_id).  Values are the full reference text.
EXEMPLAR_TEXTS: dict[tuple[str, str], str] = {
    # ── 中文 ──
    ("zh", "zhangailing"): (
        "上海為了「節省天光」，將所有的時鐘都撥快了一小時，然而白公館裏說：「我們用的是老鐘。」"
        "他們的十點鐘是人家的十一點。他們唱歌唱走了板，跟不上生命的胡琴。"
        "胡琴咿咿呀呀拉着，在萬盞燈的夜晚，拉過來又拉過去，說不盡的蒼涼的故事——不問也罷！"
        "白流蘇，這時候，正對著鏡子，在那兒試她的旗袍。"
        "她這件旗袍，做得特別的長，直垂到腳踝上。"
        "她看著鏡子裏的自己，不由得自憐起來。"
        "她從前有過許多男人，可是他們都不過是到她這兒來混混，沒有一個真心待她的。"
        "她現在已經三十出頭了，往日的青春，早已成了過眼雲煙。"
        "她覺得自己像是站在一片廢墟上，四周都是斷壁殘垣，看不到一點希望。"
        "柳原在燈下看著她，說：\"你知道麼？你的特長是低頭。\""
        "流蘇吃驚地抬起頭來。"
        "柳原道：\"有人善於說話，有人善於笑，有人善於管家，你是善於低頭的。\""
        "流蘇道：\"我什麼都不會。我是頂無用的人。\""
        "柳原笑道：\"無用的女人是最厲害的女人。\""
        "她不懂這話是什麼意思，可是直覺地感到不是好話。"
        "她那時還年輕，不知道命運贈送的禮物，早已在暗中標好了價格。"
    ),
    ("zh", "shencongwen"): (
        "由四川過湖南去，靠東有一條官路。這官路將近湘西邊境到了一個地方名為「茶峒」的小山城時，"
        "有一小溪，溪邊有座白色小塔，塔下住了一戶單獨的人家。"
        "這人家只一個老人，一個女孩子，一隻黃狗。"
        "小溪流下去，繞山岨流去了約三里便匯入茶峒大河。"
        "人若過溪越小山走去，則只一里路就到了茶峒城邊。"
        "溪流如弓背，山路如弓弦，故遠近有了小小差異。"
        "小溪寬約廿丈，河床為大片石頭作成。"
        "靜靜的河水即或深到一篙不能落底，卻依然清澈透明，河中游魚來去皆可以計數。"
        "茶峒地方憑水依山築城，近山的一面，城牆如一條長蛇，緣山爬去。"
        "臨水一面則在城外河邊留出餘地設碼頭，灣泊小小篷船。"
        "船下行時運桐油青鹽，上行則運棉花棉紗以及布匹雜糧同海味。"
        "貫串各個碼頭有一條河街，人家房子多一半著陸，一半在水，因為餘地有限，"
        "那些房子莫不設有吊腳樓。"
    ),
    ("zh", "luxun"): (
        "我冒了嚴寒，回到相隔二千餘里，別了二十餘年的故鄉去。"
        "時候既然是深冬；漸近故鄉時，天氣又陰晦了，冷風吹進船艙中，嗚嗚的響，"
        "從篷隙向外一望，蒼黃的天底下，遠近橫着幾個蕭索的荒村，沒有一些活氣。"
        "我的心禁不住悲涼起來了。"
        "阿！這不是我二十年來時時記得的故鄉？"
        "我所記得的故鄉全不如此。我的故鄉好得多了。"
        "但要我記起他的美麗，說出他的佳處來，卻又沒有影像，沒有言辭了。"
        "彷彿也就如此。"
        "於是我自己解釋說：故鄉本也如此——雖然沒有進步，也未必有如我所感的悲涼，"
        "這只是我自己心情的改變罷了。"
        "因為我這次回鄉，本沒有什麼好心緒。"
        "我這次是專為了別他而來的。"
        "我們多年聚族而居的老屋，已經公同賣給別姓了，交屋的期限，只在本年。"
        "所以必須趕在正月初一以前，永別了熟識的老屋，而且遠離了熟識的故鄉，"
        "搬家到我在謀食的異地去。"
    ),
    ("zh", "longyingtai"): (
        "我慢慢地、慢慢地了解到，所謂父女母子一場，只不過意味著，"
        "你和他的緣分就是今生今世不斷地在目送他的背影漸行漸遠。"
        "你站立在小路的這一端，看著他逐漸消失在小路轉彎的地方，"
        "而且，他用背影默默告訴你：不必追。"
        "我慢慢地、慢慢地意識到，我的落寞，彷彿和另一個背影有關。"
        "博士學位讀完之後，我回到台灣教書。"
        "到大學報到第一天，父親用他那輛運送飼料的廉價小貨車長途送我。"
        "到了我才發覺，他沒開到大學正門口，而是停在側門的窄巷邊。"
        "卸下行李之後，他爬回車內，準備回去，明明發動了引擎，"
        "卻又搖下車窗，頭伸出來說：「女兒，爸爸覺得很對不起你，"
        "這種車子實在不是送大學教授的車子。」"
    ),
    ("zh", "yuqiuyu"): (
        "這是一個巨大的民族悲劇。王道士只是這齣悲劇中錯步上前的小丑。"
        "一位年輕詩人寫道，那天傍晚，當冒險家斯坦因裝滿箱子的一隊牛車正要啟程，"
        "他回頭看了一眼西天淒艷的晚霞。那裡，一個古老民族的傷口在滴血。"
        "我一直在想，如果運送這批文物的車隊中有我們中國學者，場面會是什麼樣子？"
        "他們也許會據理力爭，也許會設法拖延，也許會以自己的學術聲望擔保——"
        "但歷史沒有也許。"
        "王道士從外國人手中接過極少的銀元，換取了一大箱一大箱的經卷、絹畫、織物。"
        "敦煌文物被運走的情形，經常讓我暗自流淚。"
    ),
    ("zh", "hushih"): (
        "我這幾年來做學問，只守著一句話：「大膽的假設，小心的求證。」"
        "假設不大膽，不能有所發明；求證不小心，不能有所樹立。"
        "我每立一說，總想處處顧到證據，總想時時修改我的假設。"
        "從不把假設當作結論。"
        "我很曉得：我是一個有歷史癖的人，所以事事處處，"
        "總想尋出一個歷史的變遷的線索來。"
        "我常說：做學問要在不疑處有疑，待人要在有疑處不疑。"
        "這兩句話，是我一生行事與治學的方針。"
        "凡是一個問題，我們如果肯下一番老老實實的工夫，"
        "總可以尋出一些條理來。"
    ),
    ("zh", "feixiaotong"): (
        "中國社會是鄉土性的。"
        "我說中國社會的基層是鄉土性的，那是因為我考慮到從這基層上曾長出一層"
        "比較上和鄉土基層不完全相同的社會，而且在近百年來更在東西方接觸邊緣上"
        "發生了一種很特殊的社會。"
        "這些社會的特性我們暫時不提，將來再說。"
        "我們不妨先集中注意那些被稱為土頭土腦的鄉下人。"
        "他們才是中國社會的基層。"
        "我們說鄉下人土氣，雖則似乎帶著幾分藐視的意味，"
        "但這個土字卻用得很好。"
        "土字的基本意義是指泥土。"
        "鄉下人離不了泥土，因為在鄉下住，種地是最基本的謀生辦法。"
    ),
    # ── English ──
    ("en", "nabokov"): (
        "Lolita, light of my life, fire of my loins. My sin, my soul. "
        "Lo-lee-ta: the tip of the tongue taking a trip of three steps down the palate "
        "to tap, at three, on the teeth. Lo. Lee. Ta. "
        "She was Lo, plain Lo, in the morning, standing four feet ten in one sock. "
        "She was Lola in slacks. She was Dolly at school. She was Dolores on the dotted line. "
        "But in my arms she was always Lolita. "
        "Did she have a precursor? She did, indeed she did. "
        "In point of fact, there might have been no Lolita at all had I not loved, "
        "one summer, an initial girl-child. In a princedom by the sea. "
        "Oh when? About as many years before Lolita was born as my age was that summer. "
        "You can always count on a murderer for a fancy prose style. "
        "Ladies and gentlemen of the jury, exhibit number one is what the seraphs, "
        "the misinformed, simple, noble-winged seraphs, envied. Look at this tangle of thorns."
    ),
    ("en", "hemingway"): (
        "He was an old man who fished alone in a skiff in the Gulf Stream "
        "and he had gone eighty-four days now without taking a fish. "
        "In the first forty days a boy had been with him. "
        "But after forty days without a fish the boy's parents had told him "
        "that the old man was now definitely and finally salao, "
        "which is the worst form of unlucky, and the boy had gone at their orders "
        "in another boat which caught three good fish the first week. "
        "It made the boy sad to see the old man come in each day with his skiff empty "
        "and he always went down to help him carry either the coiled lines "
        "or the gaff and harpoon and the sail that was furled around the mast. "
        "The sail was patched with flour sacks and, furled, "
        "it looked like the flag of permanent defeat. "
        "The old man was thin and gaunt with deep wrinkles in the back of his neck. "
        "The brown blotches of the benevolent skin cancer "
        "the sun brings from its reflection on the tropic sea were on his cheeks."
    ),
    ("en", "austen"): (
        "It is a truth universally acknowledged, that a single man in possession of a good fortune, "
        "must be in want of a wife. "
        "However little known the feelings or views of such a man may be "
        "on his first entering a neighbourhood, this truth is so well fixed "
        "in the minds of the surrounding families, that he is considered "
        "as the rightful property of some one or other of their daughters. "
        "\"My dear Mr. Bennet,\" said his lady to him one day, "
        "\"have you heard that Netherfield Park is let at last?\" "
        "Mr. Bennet replied that he had not. "
        "\"But it is,\" returned she; \"for Mrs. Long has just been here, "
        "and she told me all about it.\" "
        "Mr. Bennet made no answer. "
        "\"Do you not want to know who has taken it?\" cried his wife impatiently. "
        "\"You want to tell me, and I have no objection to hearing it.\" "
        "This was invitation enough. "
        "\"Why, my dear, you must know, Mrs. Long says that Netherfield is taken "
        "by a young man of large fortune from the north of England.\""
    ),
    ("en", "didion"): (
        "We tell ourselves stories in order to live. "
        "The princess is caged in the consulate. "
        "The man with the candy will lead the children into the sea. "
        "The naked woman on the ledge outside the window across the way "
        "is a suicide, not a photograph. "
        "We look for the sermon in the suicide, "
        "for the social or moral lesson in the murder of five. "
        "We interpret what we see, select the most workable of the multiple choices. "
        "We live entirely, especially if we are writers, "
        "by the imposition of a narrative line upon disparate images, "
        "by the \"ideas\" with which we have learned to freeze "
        "the shifting phantasmagoria which is our actual experience."
    ),
    ("en", "dfwallace"): (
        "The enormous, pungent, and extremely well-marketed Maine Lobster Festival "
        "is held every late July in the state's midcoast region, "
        "meaning the western side of Penobscot Bay, "
        "the nerve stem of Maine's lobster industry. "
        "What's called the midcoast runs from Owl's Head and Thomaston in the south "
        "to Belfast in the north. "
        "The region's two main communities are Camden, "
        "with its very old money and yachty harbor and five-star restaurants "
        "and phenomenal B&Bs, and Rockland, a serious old fishing town "
        "that hosts the Festival every summer in historic Harbor Park, "
        "right along the water. "
        "Tourism and lobster are the midcoast region's two main industries, "
        "and they're both warm-weather enterprises, "
        "and the Maine Lobster Festival represents less an intersection "
        "of the industries than a deliberate collision."
    ),
    ("en", "orwell"): (
        "Most people who bother with the matter at all would admit that "
        "the English language is in a bad way, but it is generally assumed "
        "that we cannot by conscious action do anything about it. "
        "Our civilization is decadent and our language — so the argument runs — "
        "must inevitably share in the general collapse. "
        "It follows that any struggle against the abuse of language "
        "is a sentimental archaism, like preferring candles to electric light "
        "or hansom cabs to aeroplanes. "
        "Underneath this lies the half-conscious belief that language "
        "is a natural growth and not an instrument which we shape for our own purposes. "
        "Now, it is clear that the decline of a language must ultimately have "
        "political and economic causes: it is not due simply to the bad influence "
        "of this or that individual writer."
    ),
    ("en", "russell"): (
        "Is there any knowledge in the world which is so certain "
        "that no reasonable man could doubt it? "
        "This question, which at first sight might not seem difficult, "
        "is really one of the most difficult that can be asked. "
        "When we have realized the obstacles in the way of a straightforward "
        "and confident answer, we shall be well launched on the study of philosophy — "
        "for philosophy is merely the attempt to answer such ultimate questions, "
        "not carelessly and dogmatically, as we do in ordinary life "
        "and even in the sciences, but critically, "
        "after exploring all that makes such questions puzzling, "
        "and after realizing all the vagueness and confusion "
        "that underlie our ordinary ideas. "
        "In daily life, we assume as certain many things which, "
        "on a closer scrutiny, are found to be so full of apparent contradictions "
        "that only a great amount of thought enables us to know "
        "what it is that we really may believe."
    ),
}

# Pre-computed profiles.  Keys are (workspace_mode, exemplar_id).
# Populated by the regeneration script.
_PROFILES: dict[tuple[str, str], dict[str, Any]] = {}


def get_exemplar_profile(reference_text: str) -> dict[str, Any] | None:
    """Return a pre-computed style profile for *reference_text*, or ``None``.

    The match is exact after whitespace normalisation (both sides are stripped
    and collapsed to single spaces before comparison).
    """
    if not reference_text or not reference_text.strip():
        return None
    normalised = " ".join(reference_text.strip().split())
    for (mode, eid), text in EXEMPLAR_TEXTS.items():
        if " ".join(text.strip().split()) == normalised:
            return _PROFILES.get((mode, eid))
    return None


def _load_profiles() -> None:
    """Try to import pre-computed profiles from the data module.

    Keys are normalised to ``(mode, exemplar_id)`` tuples on load.
    """
    global _PROFILES  # noqa: PLW0603
    try:
        from .exemplar_profiles_data import PROFILES as _raw  # type: ignore[assignment]
    except ImportError:
        _raw = {}
    _normalised: dict[tuple[str, str], dict[str, Any]] = {}
    for key, value in (_raw or {}).items():
        if isinstance(key, str) and "," in key:
            mode, eid = key.split(",", 1)
            _normalised[(mode, eid)] = value
        elif isinstance(key, tuple):
            _normalised[key] = value
    _PROFILES = _normalised


_load_profiles()
