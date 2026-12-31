"""Deterministic English workload. No dependency on the coaching notes or labels."""

import hashlib
from itertools import product
from random import Random

VERSION = "club-practice-v1"
SEED = 1729

# The first field is a coaching cue, the second a separately phrased question topic.
DRILLS = (
    ("watch the seam until the ball reaches the bat", "tracking a swinging ball"),
    ("play late under the eyes against the moving ball", "waiting longer to defend"),
    ("drop the bat straight down to block a yorker", "keeping a full delivery out"),
    ("keep the top hand firm through a straight drive", "driving back past the bowler"),
    ("let a wide ball go past the off stump", "leaving tempting balls alone"),
    ("roll the wrists to keep the pull shot down", "controlling a hook off the back foot"),
    ("sweep spin along the ground behind square", "scoring safely against slow bowling"),
    ("read the turn before stepping down the pitch", "advancing to a spinner"),
    ("angle the face to guide a single into the gap", "rotating the strike"),
    ("choose a boundary option before the final over", "finishing a tight run chase"),
    ("call loudly before setting off for a quick run", "avoiding a mix up between partners"),
    ("turn towards the fielder after grounding the bat", "coming back for another run"),
    ("run a straight line outside the worn strip", "keeping running lanes clear"),
    ("stand back from the stumps to collect extra bounce", "keeping on a lively surface"),
    ("take the ball with soft gloves beside the bails", "a fast stumping chance"),
    ("get behind a skidding ball before gathering it", "stopping a low drive"),
    ("attack the pickup and throw to the closer end", "a direct hit from the ring"),
    ("relay the throw from deep cover to the keeper", "getting a return in from the rope"),
    ("call for the high catch and settle under the ball", "claiming a skier in a crowd"),
    ("stay low and give with the hands at slip", "holding an edge behind the wicket"),
    ("land the front foot just behind the crease", "avoiding a no ball"),
    ("release the ball with an upright seam", "consistent seam position"),
    ("aim a slower ball at the base of off stump", "disguising a change of pace"),
    ("keep the run up smooth into the delivery stride", "finding rhythm before release"),
    ("use a wider angle to make the ball drift", "changing the angle of spin"),
    ("set a catching cover for the lofted drive", "tempting a batter over the infield"),
    ("move fine leg back to protect the short boundary", "covering a small leg side"),
    ("check the grip before playing with a damp handle", "a bat slipping in wet weather"),
    ("compare the balance of a light bat and a heavy bat", "choosing a bat weight"),
    ("adjust the pads to allow a full stride", "footwork with bulky protective gear"),
    ("test the spikes on a damp patch of grass", "traction on a wet outfield"),
    ("check the helmet strap before facing a quick bowler", "fitting head protection"),
)
GROUPS = (
    "The opening pair",
    "The junior squad",
    "The club captain",
    "The visiting team",
    "The reserve side",
    "The new players",
    "The academy coach",
    "The senior squad",
)
CONTEXTS = (
    "during a short morning session",
    "before the weekend match",
    "after the lunch break",
    "at the indoor cricket centre",
    "on a windy evening",
    "while the ground dries",
    "at the end of a long practice",
    "ahead of a cup final",
)
METHODS = (
    "will film how to",
    "will discuss how to",
    "will demonstrate how to",
    "will review match footage to learn how to",
)
QUESTIONS = (
    "What would a coach suggest for {}?",
    "How can a new player practise {} before a match?",
    "Which net session could help with {} on a breezy day?",
    "Can teammates use a video to work on {}?",
)


def workload(size: int, query_count: int) -> tuple[list[str], list[str]]:
    """Permute combinations before rendering so smoke and smaller runs are prefixes."""
    combinations = list(product(DRILLS, GROUPS, CONTEXTS, METHODS))
    prompts = list(product(DRILLS, QUESTIONS))
    rng = Random(SEED)
    rng.shuffle(combinations)
    rng.shuffle(prompts)
    if not 1 <= size <= len(combinations) or not 1 <= query_count <= len(prompts):
        raise ValueError("Unsupported workload size.")
    texts = [
        f"{group} {method} {cue} {context}."
        for (cue, _), group, context, method in combinations[:size]
    ]
    queries = [question.format(topic) for (_, topic), question in prompts[:query_count]]
    return texts, queries


def ordered_hash(texts: list[str]) -> str:
    return hashlib.sha256("\n".join(texts).encode("utf-8")).hexdigest()
