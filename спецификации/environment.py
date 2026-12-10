import sys
from pathlib import Path

# генератор лежит в корне проекта
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def before_scenario(context, scenario):
    from generator.world import World, load_config

    context.world = World()
    context.cfg = load_config()
    context.case = None
    context.reasons = None
