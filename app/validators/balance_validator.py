"""
Pure-Python balance checks — fast pre-validation before LLM balance validator.
"""

from __future__ import annotations

from ..schemas.analysis import PartyAnalysis
from ..schemas.encounters import Encounter, EncounterDifficulty
from ..schemas.rewards import Reward, MagicItemRarity, CampaignStage, RewardPackage
from ..schemas.validation import ValidationIssue, ValidationSeverity, ValidationCategory
from ..utils.logging_utils import get_logger

logger = get_logger(__name__)

# XP thresholds per character per difficulty (DMG table, approximated)
XP_THRESHOLDS: dict[int, dict[str, int]] = {
    1:  {"easy": 25,   "medium": 50,   "hard": 75,   "deadly": 100},
    2:  {"easy": 50,   "medium": 100,  "hard": 150,  "deadly": 200},
    3:  {"easy": 75,   "medium": 150,  "hard": 225,  "deadly": 400},
    4:  {"easy": 125,  "medium": 250,  "hard": 375,  "deadly": 500},
    5:  {"easy": 250,  "medium": 500,  "hard": 750,  "deadly": 1100},
    6:  {"easy": 300,  "medium": 600,  "hard": 900,  "deadly": 1400},
    7:  {"easy": 350,  "medium": 750,  "hard": 1100, "deadly": 1700},
    8:  {"easy": 450,  "medium": 900,  "hard": 1400, "deadly": 2100},
    9:  {"easy": 550,  "medium": 1100, "hard": 1600, "deadly": 2400},
    10: {"easy": 600,  "medium": 1200, "hard": 1900, "deadly": 2800},
    11: {"easy": 800,  "medium": 1600, "hard": 2400, "deadly": 3600},
    12: {"easy": 1000, "medium": 2000, "hard": 3000, "deadly": 4500},
    13: {"easy": 1100, "medium": 2200, "hard": 3400, "deadly": 5100},
    14: {"easy": 1250, "medium": 2500, "hard": 3800, "deadly": 5700},
    15: {"easy": 1400, "medium": 2800, "hard": 4300, "deadly": 6400},
    16: {"easy": 1600, "medium": 3200, "hard": 4800, "deadly": 7200},
    17: {"easy": 2000, "medium": 3900, "hard": 5900, "deadly": 8800},
    18: {"easy": 2100, "medium": 4200, "hard": 6300, "deadly": 9500},
    19: {"easy": 2400, "medium": 4900, "hard": 7300, "deadly": 10900},
    20: {"easy": 2800, "medium": 5700, "hard": 8500, "deadly": 12700},
}


class BalanceValidator:
    """
    Pure Python balance checking.
    Uses DMG XP thresholds and rarity tables.
    """

    def validate_encounter(
        self,
        encounter: Encounter,
        party_analysis: PartyAnalysis,
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        level = int(party_analysis.average_level)
        level = max(1, min(20, level))
        thresholds = XP_THRESHOLDS[level]
        xp_per_player = encounter.xp_per_player()

        # Check if encounter is above deadly
        if xp_per_player > thresholds["deadly"] * 1.5:
            issues.append(ValidationIssue(
                issue_id=f"balance_overpowered_{encounter.encounter_id}",
                severity=ValidationSeverity.CRITICAL,
                category=ValidationCategory.BALANCE,
                title="Encounter significantly exceeds deadly threshold",
                description=(
                    f"Encounter '{encounter.title}' has {xp_per_player:.0f} XP/player "
                    f"vs deadly threshold of {thresholds['deadly']} for level {level}. "
                    f"This is a likely TPK."
                ),
                affected_element_ids=[encounter.encounter_id],
                suggested_fix=(
                    f"Reduce enemy count or CR. Target ≤{thresholds['deadly']} XP/player."
                ),
            ))
        elif xp_per_player > thresholds["deadly"]:
            issues.append(ValidationIssue(
                issue_id=f"balance_deadly_{encounter.encounter_id}",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.BALANCE,
                title="Encounter at deadly difficulty",
                description=(
                    f"Encounter '{encounter.title}' is deadly "
                    f"({xp_per_player:.0f} XP/player). "
                    f"Use intentionally for climax moments only."
                ),
                affected_element_ids=[encounter.encounter_id],
                suggested_fix="Ensure this is a narrative climax. Add escape options.",
            ))

        return issues

    def validate_rewards(
        self, package: RewardPackage
    ) -> list[ValidationIssue]:
        issues: list[ValidationIssue] = []
        inappropriate = package.inappropriate_rewards()
        for reward in inappropriate:
            issues.append(ValidationIssue(
                issue_id=f"balance_reward_rarity_{reward.reward_id}",
                severity=ValidationSeverity.WARNING,
                category=ValidationCategory.PROGRESSION,
                title="Reward rarity inappropriate for campaign stage",
                description=(
                    f"'{reward.name}' is {reward.rarity} "
                    f"but campaign stage is {package.campaign_stage}."
                ),
                affected_element_ids=[reward.reward_id, package.package_id],
                suggested_fix=(
                    f"Downgrade to uncommon/rare for {package.campaign_stage} stage, "
                    f"or delay this reward to a later campaign stage."
                ),
            ))
        return issues
