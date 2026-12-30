"""bgrl-eval match on all 150 unseen tracks. bgrl-eval alone plays only the few in
specs.eval_specs. All other arguments are those of bgrl-eval match:

    python tools/eval_unseen.py bot:pacer bot:steady bot:steady bot:steady --games 1
    python tools/eval_unseen.py --features RUN/STEP bot:pacer bot:pacer bot:pacer --games 2

Every track is raced once from each rotation of the seats, times --games.
"""

import json
import sys

from bgrl.eval.cli import main

from heat.specs import unseen_specs

if __name__ == "__main__":
    args = sys.argv[1:]
    features = "--features" in args
    for spec in unseen_specs(features):
        args += ["--spec", json.dumps(spec, separators=(",", ":"))]
    sys.exit(main(["match", "--game", "heat.game:GAME"]
                  + [a for a in args if a != "--features"]))
