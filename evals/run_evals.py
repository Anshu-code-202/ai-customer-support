from dataclasses import dataclass
import re
import time
import os
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext

from app.ai.decide import decide
from app.ai.schemas import Decision
from evals.golden_emails import GOLDEN_EMAILS


@dataclass
class SectionMatches(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.section == ctx.expected_output["section"]


@dataclass
class ActionMatches(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.action == ctx.expected_output["action"]


def run_pipeline(email: str) -> Decision:
    for attempt in range(5):
        try:
            result = decide(email)
            time.sleep(15)   # spread requests out
            return result
        except Exception as e:
                    
            msg = str(e)
            print(msg[:500])          # shows which quota failed
            if "PerDay" in msg:
                raise SystemExit("Daily free quota used up. Try again after the reset.")
            if "429" not in msg or attempt == 4:
                raise
        
            # Google says "Please retry in 56.0s", so wait that long
            match = re.search(r"retry in ([\d.]+)s", msg)
            wait = float(match.group(1)) + 2 if match else 60
            print(f"Rate limited, waiting {wait:.0f}s (attempt {attempt + 1}/5)")
            time.sleep(wait)

limit = int(os.getenv("EVAL_LIMIT", "0"))
selected = GOLDEN_EMAILS[:limit] if limit else GOLDEN_EMAILS

dataset = Dataset(
    name="golden-emails",
    cases=[
        Case(
            name=case["name"],
            inputs=case["email"],
            expected_output={"section": case["section"], "action": case["action"]},
        )
        for case in selected
    ],
    evaluators=[SectionMatches(), ActionMatches()],
)

if __name__ == "__main__":
    report = dataset.evaluate_sync(run_pipeline, max_concurrency=1)
    report.print(include_input=False, include_output=True, include_durations=False)