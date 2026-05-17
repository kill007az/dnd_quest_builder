"""
Curated sample CampaignBlueprint — the "preloaded" campaign the UI host
boots into. Validated at import time via Pydantic, so any structural
mistake in this file fails fast.

Theme: Ancient-China-inspired political fantasy.
Party  : 6 PCs starting at L2, progressing to L10.
Sessions: ~24 across 4 acts.

Why curated: building a full CampaignBlueprint requires hitting 20+
cross-field validators in one shot. That's hard for free-tier providers
(Groq TPM, Gemini schema rejection) and local 14B models. The HARD work
of authoring a coherent campaign skeleton lives here; the LIVE work of
adding individual quests goes through `build_quest` — a one-Quest tool
call with a tiny output schema that any provider handles cleanly.
"""

from __future__ import annotations

from prototype.schemas import (
    CampaignBlueprint,
    Act,
    Faction,
    NPC,
    Quest,
    ReasoningStep,
    SelfCheckResult,
    Uncertainty,
    Phase,
    ReasoningType,
    Confidence,
)


# ---------------------------------------------------------------------------
# Reasoning trace — must cover all 5 phases at minimum
# ---------------------------------------------------------------------------

_REASONING = [
    ReasoningStep(
        step_number=1,
        phase=Phase.REASON,
        reasoning_type=ReasoningType.NARRATIVE,
        thought=(
            "Six PCs at L2 progressing to L10 over a long campaign needs a "
            "frame that scales with growing power: from frontier scouts to "
            "kingmakers. A succession crisis fits — ground-floor entry, "
            "imperial-scale stakes at the top."
        ),
        conclusion=(
            "Central frame: succession crisis after Emperor Wen's sudden death; "
            "five Banner Houses contend for the Jade Throne while an external "
            "cult exploits the chaos."
        ),
        confidence=Confidence.HIGH,
    ),
    ReasoningStep(
        step_number=2,
        phase=Phase.LOOKUP,
        reasoning_type=ReasoningType.LOOKUP,
        thought=(
            "D&D 5e XP for L2->L10 totals ~58,000 XP. Standard advancement "
            "assumes ~12-15 medium-difficulty encounters per level after L4. "
            "Long campaign = 20-30 sessions typical."
        ),
        conclusion=(
            "Budget: ~24 sessions across 4 acts (6 sessions/act average); "
            "L2->3 in act 1, L4->6 in act 2, L7->8 in act 3, L9->10 in act 4."
        ),
        confidence=Confidence.HIGH,
    ),
    ReasoningStep(
        step_number=3,
        phase=Phase.COMPUTE,
        reasoning_type=ReasoningType.ARITHMETIC,
        thought=(
            "6 quests baseline (one per major beat) leaves room for build_quest "
            "to add ~6-10 side quests later. Difficulty progression: easy -> "
            "medium -> hard -> deadly across acts."
        ),
        conclusion=(
            "Starting quest set: 6 quests, weighted toward medium difficulty, "
            "with a deadly climax in act 4."
        ),
        confidence=Confidence.HIGH,
    ),
    ReasoningStep(
        step_number=4,
        phase=Phase.GENERATE,
        reasoning_type=ReasoningType.NARRATIVE,
        thought=(
            "Five factions give triangulation room: two open rivals (Iron "
            "Phoenix, Azure Dragon), one neutral-but-knowing (Silent Lotus), "
            "one mercantile fence-sitter (Eight Seas), one external villain "
            "(Bone Temple)."
        ),
        conclusion=(
            "Factions designed with distinct public personas and contradictory "
            "hidden agendas to create natural quest tension."
        ),
        confidence=Confidence.HIGH,
    ),
    ReasoningStep(
        step_number=5,
        phase=Phase.SELF_CHECK,
        reasoning_type=ReasoningType.VALIDATION,
        thought=(
            "Tracing the prerequisite chain: q1 has no prereqs (entry quest); "
            "q2 requires q1; q3 requires q2; q4/q5 both require q3 (act 2 fork); "
            "q6 requires q4 OR q5 (act 3 reunion). No back-references."
        ),
        conclusion="PASS — quest dependency graph is acyclic.",
        confidence=Confidence.HIGH,
    ),
    ReasoningStep(
        step_number=6,
        phase=Phase.SELF_CHECK,
        reasoning_type=ReasoningType.VALIDATION,
        thought=(
            "Cross-checking quest.npc_ids_key against the NPC roster: every "
            "referenced id (chancellor_liu_wen, general_song_yan, abbess_yue_quan, "
            "merchant_prince_xun, princess_hua_min, priest_of_bones) exists "
            "in the npcs list."
        ),
        conclusion="PASS — all NPC references resolve.",
        confidence=Confidence.HIGH,
    ),
]


# ---------------------------------------------------------------------------
# Self-check results — at least 3 required, all PASS
# ---------------------------------------------------------------------------

_SELF_CHECKS = [
    SelfCheckResult(
        check_id="CHECK-1",
        description="Quest dependency graph is acyclic",
        status="PASS",
    ),
    SelfCheckResult(
        check_id="CHECK-2",
        description="All NPC ids referenced by quests exist in npcs list",
        status="PASS",
    ),
    SelfCheckResult(
        check_id="CHECK-3",
        description=(
            "Encounter difficulty matches party level band (easy/medium for L2-5, "
            "hard for L6-8, deadly reserved for L9-10 climax)"
        ),
        status="PASS",
    ),
]


# ---------------------------------------------------------------------------
# Factions — exactly 5, each with public/hidden tension
# ---------------------------------------------------------------------------

_FACTIONS = [
    Faction(
        faction_id="iron_phoenix_banner",
        name="The Iron Phoenix Banner",
        public_persona=(
            "Loyalist house holding the capital under Chancellor Liu Wen's regency. "
            "Claims to be the sole legitimate authority during the succession crisis."
        ),
        hidden_agenda=(
            "Chancellor Liu Wen has no intention of installing any heir. He is using "
            "the crisis to consolidate de facto imperial power for himself."
        ),
        relationships={
            "azure_dragon_banner": "open war",
            "silent_lotus_society": "wary tolerance",
            "merchant_guild_of_eight_seas": "transactional alliance",
            "bone_temple_cult": "unaware enemy",
        },
    ),
    Faction(
        faction_id="azure_dragon_banner",
        name="The Azure Dragon Banner",
        public_persona=(
            "Reformist northern army marching south to depose Chancellor Liu Wen. "
            "Led by General Song Yan, the empire's most decorated field commander."
        ),
        hidden_agenda=(
            "If the campaign drags, Song Yan plans to declare the northern provinces "
            "independent under his own dynasty rather than reunify."
        ),
        relationships={
            "iron_phoenix_banner": "open war",
            "silent_lotus_society": "uneasy alliance",
            "merchant_guild_of_eight_seas": "neutral",
            "bone_temple_cult": "unaware enemy",
        },
    ),
    Faction(
        faction_id="silent_lotus_society",
        name="The Silent Lotus Society",
        public_persona=(
            "Confederation of Buddhist monasteries maintaining strict political "
            "neutrality. Provides sanctuary and healing to all sides."
        ),
        hidden_agenda=(
            "Knows the truth about the celestial prisoner beneath the Heavenly Gate "
            "and will sacrifice the dynasty itself to keep that seal intact."
        ),
        relationships={
            "iron_phoenix_banner": "wary tolerance",
            "azure_dragon_banner": "uneasy alliance",
            "merchant_guild_of_eight_seas": "polite distance",
            "bone_temple_cult": "ancient nemesis",
        },
    ),
    Faction(
        faction_id="merchant_guild_of_eight_seas",
        name="Merchant Guild of the Eight Seas",
        public_persona=(
            "Coastal trade syndicate professing strict neutrality. Funds infrastructure "
            "and grain shipments to whichever side currently controls a port."
        ),
        hidden_agenda=(
            "Secretly funding ALL banner houses to ensure mutual exhaustion, then "
            "rebuilding the empire as a merchant republic with themselves at the top."
        ),
        relationships={
            "iron_phoenix_banner": "transactional alliance",
            "azure_dragon_banner": "neutral",
            "silent_lotus_society": "polite distance",
            "bone_temple_cult": "unknown",
        },
    ),
    Faction(
        faction_id="bone_temple_cult",
        name="The Bone Temple Cult",
        public_persona=(
            "Officially a banned heretical sect from the Northern Wastes; most of the "
            "court considers them extinct. Survivors live among bandits and necromancers."
        ),
        hidden_agenda=(
            "Working to break the Seven Seals binding a celestial prisoner beneath the "
            "Heavenly Gate. The succession war is a useful distraction; collapse of "
            "imperial oversight lets them operate freely."
        ),
        relationships={
            "iron_phoenix_banner": "unaware enemy",
            "azure_dragon_banner": "unaware enemy",
            "silent_lotus_society": "ancient nemesis",
            "merchant_guild_of_eight_seas": "unknown",
        },
    ),
]


# ---------------------------------------------------------------------------
# NPCs — 8 dossiers with public/true motivation split
# ---------------------------------------------------------------------------

_NPCS = [
    NPC(
        npc_id="chancellor_liu_wen",
        name="Chancellor Liu Wen",
        role="villain",
        faction_id="iron_phoenix_banner",
        public_motivation=(
            "Stabilize the regency and protect the dynasty's continuity until a "
            "legitimate heir can be confirmed."
        ),
        hidden_motivation=(
            "Become emperor in all but name. Has already had two rival claimants "
            "quietly poisoned and is hunting Princess Hua Min."
        ),
        secrets=[
            "Ordered the poisoning of Prince Hai (the official heir) three months ago.",
            "Has Princess Hua Min's location narrowed to three provinces.",
            "Is bargaining with the Merchant Guild for warship support if Song Yan reaches the capital.",
        ],
    ),
    NPC(
        npc_id="general_song_yan",
        name="General Song Yan",
        role="patron",
        faction_id="azure_dragon_banner",
        public_motivation=(
            "Depose the corrupt chancellor and restore the dynasty's legitimate "
            "line. The PCs are veterans of his frontier scout corps."
        ),
        hidden_motivation=(
            "If the campaign south drags past spring he will declare the northern "
            "provinces independent under his own dynasty — and expects the PCs to "
            "support him."
        ),
        secrets=[
            "Has already minted coins bearing his own image, hidden in northern vaults.",
            "Is in secret correspondence with steppe khans for cavalry support.",
        ],
    ),
    NPC(
        npc_id="abbess_yue_quan",
        name="Abbess Yue Quan",
        role="informant",
        faction_id="silent_lotus_society",
        public_motivation=(
            "Provide spiritual counsel and healing to travellers of any allegiance. "
            "Maintain the Society's tradition of strict political neutrality."
        ),
        hidden_motivation=(
            "Tests the PCs' character to decide whether they are worthy to be told "
            "the truth about the Heavenly Gate. If they are not, they must be redirected."
        ),
        secrets=[
            "The Heavenly Gate's seventh seal is weakening; the Bone Temple is the cause.",
            "Knows where Princess Hua Min is hiding — but will not reveal unprompted.",
        ],
    ),
    NPC(
        npc_id="merchant_prince_xun",
        name="Merchant Prince Xun",
        role="patron",
        faction_id="merchant_guild_of_eight_seas",
        public_motivation=(
            "Practical neutrality. Offers the PCs steady, well-paid contract work "
            "regardless of who currently holds Chang'an."
        ),
        hidden_motivation=(
            "Funding all banners to ensure mutual collapse, then installing the Guild "
            "as the empire's de facto governing body. The PCs are useful expendable assets."
        ),
        secrets=[
            "The Guild has been buying up grain reserves nationwide in anticipation of famine.",
            "Has commissioned forged imperial seals from a Bone Temple necromancer.",
        ],
    ),
    NPC(
        npc_id="lord_protector_an_wei",
        name="Lord Protector An Wei",
        role="antagonist",
        faction_id="iron_phoenix_banner",
        public_motivation=(
            "Commander of the Chancellor's personal guard. Publicly an honourable "
            "warrior dedicated to capital security."
        ),
        hidden_motivation=(
            "Personally executes the Chancellor's dirty work — assassinations, "
            "disappearances. Believes the Chancellor will eventually betray him too."
        ),
        secrets=[
            "Has begun copying the Chancellor's correspondence as insurance.",
        ],
    ),
    NPC(
        npc_id="the_jade_oracle",
        name="The Jade Oracle",
        role="wildcard",
        faction_id=None,
        public_motivation=(
            "Speaks only in riddles from a stone chamber atop the Heavenly Gate. "
            "Reputed to be ageless and possibly mad."
        ),
        hidden_motivation=(
            "Is in fact a manifestation of the celestial prisoner, slowly leaking "
            "influence through the weakening seventh seal. Helps and hinders both sides."
        ),
        secrets=[
            "Every prophecy it gives is technically true but framed to advance the prisoner's release.",
        ],
    ),
    NPC(
        npc_id="princess_hua_min",
        name="Princess Hua Min",
        role="ally",
        faction_id=None,
        public_motivation=(
            "Survive. The last unspoiled imperial bloodline, hiding in a remote "
            "lotus sanctuary under the Silent Lotus Society's protection."
        ),
        hidden_motivation=(
            "Wants no part of the throne. If pressed by the PCs, she will reveal that "
            "her abdication papers — properly witnessed — could legally dissolve the "
            "dynasty and trigger a constitutional convention."
        ),
        secrets=[
            "Has already signed conditional abdication papers, sealed in a Lotus vault.",
        ],
    ),
    NPC(
        npc_id="priest_of_bones",
        name="High Priest of Bones",
        role="villain",
        faction_id="bone_temple_cult",
        public_motivation=(
            "(Concealed identity — appears in court as a foreign envoy named Lord Kuro.) "
            "Public stance: facilitate peace negotiations between the banners."
        ),
        hidden_motivation=(
            "Break the seventh seal binding the celestial prisoner and inherit the "
            "resulting wave of cosmic chaos as the prisoner's first apostle."
        ),
        secrets=[
            "Has already corrupted three Silent Lotus monks who guard the seals.",
            "Identity as 'Lord Kuro' is forged via an ancient Bone Temple glamour.",
            "The PCs' own scout corps captain (deceased) was secretly a Bone Temple convert.",
        ],
    ),
]


# ---------------------------------------------------------------------------
# Quests — 6 starter quests with valid dependency chain
# ---------------------------------------------------------------------------

_QUESTS = [
    Quest(
        quest_id="q1_bandits_in_red_pines",
        title="Bandits in the Red Pines",
        act_number=1,
        summary=(
            "Bandits have been raiding caravans along the Red Pines trade road. "
            "The PCs, as Song Yan's frontier scouts, are dispatched to clear them out — "
            "and discover that several wear bone-carved talismans bearing an unknown sigil."
        ),
        hook=(
            "Their scout captain hands them a sealed dispatch from General Song Yan: "
            "investigate the raids, recover stolen grain, and identify the leadership."
        ),
        prerequisite_quest_ids=[],
        npc_ids_key=["general_song_yan"],
        faction_ids_involved=["azure_dragon_banner"],
        encounter_difficulty="easy",
        estimated_sessions=2.0,
    ),
    Quest(
        quest_id="q2_message_to_chang_an",
        title="Message to Chang'an",
        act_number=1,
        summary=(
            "Song Yan reveals that Emperor Wen has died and the succession is "
            "contested. He needs trusted couriers to deliver a sealed message to a "
            "specific contact inside the capital — and bring back his answer."
        ),
        hook=(
            "Promotion to special-duty couriers. The PCs ride south to Chang'an, "
            "their first encounter with the political world beyond the frontier."
        ),
        prerequisite_quest_ids=["q1_bandits_in_red_pines"],
        npc_ids_key=["general_song_yan", "abbess_yue_quan"],
        faction_ids_involved=["azure_dragon_banner", "silent_lotus_society"],
        encounter_difficulty="medium",
        estimated_sessions=3.0,
    ),
    Quest(
        quest_id="q3_audience_at_the_jade_throne",
        title="Audience at the Jade Throne",
        act_number=2,
        summary=(
            "The PCs are presented at court. They meet Chancellor Liu Wen, are "
            "questioned by Lord Protector An Wei, and receive an unsolicited offer "
            "of work from Merchant Prince Xun. A foreign envoy 'Lord Kuro' studies "
            "them with unusual interest."
        ),
        hook=(
            "Whatever they choose to say or omit in court determines who tries to "
            "recruit, bribe, or eliminate them in the coming weeks."
        ),
        prerequisite_quest_ids=["q2_message_to_chang_an"],
        npc_ids_key=[
            "chancellor_liu_wen",
            "lord_protector_an_wei",
            "merchant_prince_xun",
            "priest_of_bones",
        ],
        faction_ids_involved=[
            "iron_phoenix_banner",
            "merchant_guild_of_eight_seas",
        ],
        encounter_difficulty="medium",
        estimated_sessions=3.0,
    ),
    Quest(
        quest_id="q4_the_missing_princess",
        title="The Missing Princess",
        act_number=2,
        summary=(
            "Whispers reach the PCs that Princess Hua Min is alive and hiding. "
            "Both the Chancellor's men and unknown agents are converging on her "
            "location. The PCs must find her first."
        ),
        hook=(
            "Abbess Yue Quan, if approached with sufficient courtesy, gives them a "
            "single coded jade pendant — and a single chance to reach the sanctuary "
            "before An Wei does."
        ),
        prerequisite_quest_ids=["q3_audience_at_the_jade_throne"],
        npc_ids_key=[
            "princess_hua_min",
            "abbess_yue_quan",
            "lord_protector_an_wei",
        ],
        faction_ids_involved=[
            "silent_lotus_society",
            "iron_phoenix_banner",
        ],
        encounter_difficulty="hard",
        estimated_sessions=4.0,
    ),
    Quest(
        quest_id="q5_the_xun_compact",
        title="The Xun Compact",
        act_number=2,
        summary=(
            "Merchant Prince Xun proposes a formal compact: in exchange for a discreet "
            "favour — escorting a 'normal' grain shipment past Bone Temple checkpoints — "
            "the PCs gain access to Guild ships, intelligence, and a substantial purse."
        ),
        hook=(
            "The grain shipment is, of course, not just grain. The PCs may accept, "
            "refuse, or pretend to accept while quietly inspecting the cargo."
        ),
        prerequisite_quest_ids=["q3_audience_at_the_jade_throne"],
        npc_ids_key=["merchant_prince_xun"],
        faction_ids_involved=[
            "merchant_guild_of_eight_seas",
            "bone_temple_cult",
        ],
        encounter_difficulty="medium",
        estimated_sessions=3.0,
    ),
    Quest(
        quest_id="q6_seal_of_the_heavenly_gate",
        title="Seal of the Heavenly Gate",
        act_number=3,
        summary=(
            "Whatever paths q4 and q5 took, the PCs' converging trails now lead them "
            "to the Heavenly Gate — an ancient cliff-temple in the western mountains. "
            "The Jade Oracle awaits. So does the High Priest of Bones."
        ),
        hook=(
            "A celestial sign — falling jade-coloured stars — appears over the western "
            "ranges, and the abbess sends word that 'the seventh seal is bleeding'."
        ),
        prerequisite_quest_ids=[
            "q4_the_missing_princess",
            "q5_the_xun_compact",
        ],
        npc_ids_key=[
            "the_jade_oracle",
            "abbess_yue_quan",
            "priest_of_bones",
        ],
        faction_ids_involved=[
            "silent_lotus_society",
            "bone_temple_cult",
        ],
        encounter_difficulty="hard",
        estimated_sessions=4.0,
    ),
]


# ---------------------------------------------------------------------------
# Acts — quest_ids must match the quests above
# ---------------------------------------------------------------------------

_ACTS = [
    Act(
        act_number=1,
        title="The Frontier (L2 → L3)",
        summary=(
            "The PCs serve as Song Yan's frontier scouts on the northern marches. "
            "They are introduced to the political world only at the very end of the act."
        ),
        quest_ids=["q1_bandits_in_red_pines", "q2_message_to_chang_an"],
    ),
    Act(
        act_number=2,
        title="Capital Intrigue (L4 → L6)",
        summary=(
            "Chang'an. Court factions, hidden alliances, and the unfolding hunt for "
            "Princess Hua Min. The PCs accumulate compromises that will define their "
            "endgame allegiance."
        ),
        quest_ids=[
            "q3_audience_at_the_jade_throne",
            "q4_the_missing_princess",
            "q5_the_xun_compact",
        ],
    ),
    Act(
        act_number=3,
        title="Ancient Vaults (L7 → L8)",
        summary=(
            "The succession war recedes into the background as the PCs uncover the "
            "true threat: the seventh seal of the Heavenly Gate is failing. The Jade "
            "Oracle becomes both informant and antagonist."
        ),
        quest_ids=["q6_seal_of_the_heavenly_gate"],
    ),
    Act(
        act_number=4,
        title="Kingmakers (L9 → L10)",
        summary=(
            "The PCs must decide which banner — if any — survives, AND whether the "
            "celestial prisoner stays bound. Quests for this act are open: use "
            "build_quest to add them as the campaign unfolds."
        ),
        quest_ids=[],
    ),
]


# ---------------------------------------------------------------------------
# Uncertainties + fallbacks (realistic; demonstrates the panel)
# ---------------------------------------------------------------------------

_UNCERTAINTIES = [
    Uncertainty(
        topic="Tone calibration for political intrigue",
        reason=(
            "DM did not specify how much they want backstabbing vs. honour-bound "
            "antagonism. Designed factions to support either reading."
        ),
        fallback_chosen=(
            "Hidden agendas are written so that revealing them feels betrayal-shaped, "
            "but no faction acts purely from cruelty."
        ),
        dm_should_verify="DM may want to dial Lord An Wei more or less ruthless.",
    ),
    Uncertainty(
        topic="Sixth party member's class",
        reason="Party brief said '2 melee, 1 ranged, 2 casters, 1 healer' — six total, but only five class slots specified.",
        fallback_chosen="Left the sixth slot unspecified so the DM can fill it from their player's choice.",
        dm_should_verify="Confirm the sixth PC's class before final session 0.",
    ),
]

_FALLBACKS = [
    "Lethality: defaulted to 'medium' (DM did not specify; encounter difficulty curve assumes party of 6 is averagely optimized).",
    "Magic level: defaulted to 'standard 5e' (DM did not specify).",
    "Reward economy: not authored in this skeleton; use build_quest to add reward-bearing side quests.",
]


# ---------------------------------------------------------------------------
# Assembled blueprint — validated at import time
# ---------------------------------------------------------------------------

SAMPLE_BLUEPRINT_MODEL = CampaignBlueprint(
    turn_number=1,
    turn_summary="curated sample blueprint loaded at startup",
    reasoning_steps=_REASONING,
    self_check_results=_SELF_CHECKS,
    uncertainties=_UNCERTAINTIES,
    fallbacks_applied=_FALLBACKS,
    title="The Five Banners of Chang'an",
    logline=(
        "A succession crisis in the fading dynasty of Liang drags six frontier scouts "
        "from forgotten outposts to kingmakers, while a forgotten cult races to break "
        "the seal binding a celestial prisoner beneath the Heavenly Gate."
    ),
    tone="dark political fantasy",
    central_conflict=(
        "Emperor Wen has died without naming an heir. Five Banner Houses each claim "
        "legitimate succession, but their war is the screen behind which the Bone "
        "Temple Cult works to break the seventh seal of the Heavenly Gate — releasing "
        "an ancient celestial prisoner whose freedom would unmake the dynasty entirely."
    ),
    themes=[
        "succession and legitimacy",
        "the hidden costs of power",
        "loyalty vs duty",
        "twilight of an empire",
        "family as both refuge and trap",
    ],
    setting_summary=(
        "The empire of Liang — a late-Tang-Dynasty-inspired civilization in slow "
        "decline. Capital at Chang'an, frontier marches against steppe khans to the "
        "north, mercantile coastal cities to the south, and the Heavenly Gate temple "
        "complex in the western mountains. Magic is standard 5e: real but rare; most "
        "common folk consider true sorcery either monastic discipline or heresy."
    ),
    estimated_sessions=24,
    acts=_ACTS,
    factions=_FACTIONS,
    npcs=_NPCS,
    quests=_QUESTS,
)


SAMPLE_BLUEPRINT_DICT: dict = SAMPLE_BLUEPRINT_MODEL.model_dump(mode="json")


__all__ = ["SAMPLE_BLUEPRINT_MODEL", "SAMPLE_BLUEPRINT_DICT"]
