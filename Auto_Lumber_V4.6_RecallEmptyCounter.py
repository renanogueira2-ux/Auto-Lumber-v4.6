from System.Collections.Generic import List
from System import Byte
import time

DEBUG = True
MAX_WEIGHT = 590
STEP = 2
MOVE_RADIUS = 1
MOVE_PAUSE = 2500
blocked_positions = set()
HARVEST_TIMEOUT = 6000
EMPTY_CONFIRMATIONS = 3
RECALL_EMPTY_CONFIRMATIONS = 20

RECALL_SCROLL_GRAPHIC = 0x1F4C
HOME_RUNE_GRAPHIC = 0x1F14
RECALL_TIMEOUT = 10
RECALL_RETRIES = 2

AXE_IDS = [0x0F43,0x0F45]

EMPTY_TEXT = "There's not enough wood here to harvest."

last_harvest_position = None

# Recall companion script monitoring
RECALL_SCRIPT = "Recall.py"
AUTO_START_RECALL = True
CHECK_RECALL_EVERY = 30
_last_recall_check = 0

def check_recall():
    global _last_recall_check
    now = time.time()
    if now - _last_recall_check < CHECK_RECALL_EVERY:
        return
    _last_recall_check = now
    try:
        running = Misc.ScriptStatus(RECALL_SCRIPT)
    except Exception as ex:
        log("ScriptStatus unavailable: %s" % ex, 33)
        return
    if running:
        return
    if AUTO_START_RECALL:
        log("Recall not running. Starting %s..." % RECALL_SCRIPT, 33)
        try:
            Misc.ScriptRun(RECALL_SCRIPT)
        except Exception as ex:
            log("Unable to start Recall: %s" % ex, 33)
    else:
        log("WARNING: Recall script is NOT running!", 33)


def log(msg,color=88):
    if DEBUG:
        Misc.SendMessage("[Lumber] "+msg,color)


# ==========================================================
# Find Recall Scroll
# ==========================================================
def findRecallScroll():
    return Items.FindByID(RECALL_SCROLL_GRAPHIC,-1,Player.Backpack.Serial)

# ==========================================================
# Find Home Rune
# ==========================================================
def findHomeRune():
    return Items.FindByID(HOME_RUNE_GRAPHIC,-1,Player.Backpack.Serial)

# ==========================================================
# Recall
# ==========================================================
def recall():
    for attempt in range(RECALL_RETRIES):
        log("Recall attempt %d/%d" % (attempt+1, RECALL_RETRIES),65)

        scroll = findRecallScroll()
        if scroll is None:
            log("No Recall Scroll found!",33)
            return False

        rune = findHomeRune()
        if rune is None:
            log("Home Rune not found!",33)
            return False

        startPos = (Player.Position.X, Player.Position.Y, Player.Position.Z)

        log("Using Recall Scroll...",65)
        Items.UseItem(scroll)

        if not Target.WaitForTarget(5000,True):
            log("Failed to obtain target cursor.",33)
            continue

        log("Targeting Home Rune...",65)
        Target.TargetExecute(rune.Serial)

        log("Waiting for recall...",65)

        end = time.time() + RECALL_TIMEOUT
        while time.time() < end:
            cur = (Player.Position.X, Player.Position.Y, Player.Position.Z)
            if cur != startPos:
                log("Recall successful.",65)
                return True
            Misc.Pause(100)

        log("Recall attempt failed.",33)
        Misc.Pause(2000)

    log("Recall failed after %d attempts." % RECALL_RETRIES,33)
    return False


def find_hatchet():
    for g in AXE_IDS:
        itm = Items.FindByID(g,-1,Player.Backpack.Serial)
        if itm:
            return itm
    return None

def chop():
    global last_harvest_position
    axe = find_hatchet()
    if axe is None:
        return "STOP"

    last_harvest_position = (Player.Position.X, Player.Position.Y)

    before = len(Journal.GetJournalEntry(-1))

    Items.UseItem(axe)

    if not Target.WaitForTarget(2000,False):
        return "FAIL"

    Target.TargetExecute(Player.Serial)

    last_activity = time.time()
    harvested = False

    while (time.time()-last_activity)*1000 < HARVEST_TIMEOUT:

        entries = Journal.GetJournalEntry(-1)
        if len(entries) > before:
            new_entries = entries[before:]
            before = len(entries)

            for e in new_entries:
                txt = e.Text.strip() if hasattr(e,"Text") else ""

                if not txt:
                    continue

                log("Journal: " + txt, 68)

                if txt.startswith("You chop some"):
                    harvested = True
                    last_activity = time.time()
                    continue

                if txt == EMPTY_TEXT:
                    if harvested:
                        return "SUCCESS"
                    return "EMPTY"

                if "worn out" in txt or "broke" in txt:
                    return "BROKEN"

        Misc.Pause(50)

    return "EMPTY"

def move_next():
    base_x = Player.Position.X + STEP
    base_y = Player.Position.Y

    offsets = [
        (0,0),
        (1,0),(-1,0),(0,1),(0,-1),
        (1,1),(-1,-1),(1,-1),(-1,1)
    ]

    for ox, oy in offsets:

        x = base_x + ox
        y = base_y + oy

        if (x, y) in blocked_positions:
            continue

        start_x = Player.Position.X
        start_y = Player.Position.Y

        log("Trying (%d,%d)" % (x, y), 68)

        Player.PathFindTo(x, y, Player.Position.Z)
        Misc.Pause(MOVE_PAUSE)

        dx = abs(Player.Position.X - x)
        dy = abs(Player.Position.Y - y)

        if last_harvest_position is not None:
            hx, hy = last_harvest_position
            harvest_dist = max(abs(Player.Position.X-hx), abs(Player.Position.Y-hy))
        else:
            harvest_dist = 0

        if dx <= MOVE_RADIUS and dy <= MOVE_RADIUS and harvest_dist >= STEP:
            log("Successfully left harvest area.",65)
            return True

        if harvest_dist >= STEP:
            log("Moved away from harvest area.",65)
            return True

        log("Still in same harvest area (%d tiles)." % harvest_dist,33)

        blocked_positions.add((x, y))
        log("Blocked (%d,%d)" % (x, y), 33)

    log("No reachable destination. Skipping.", 33)
    return False


log("Auto Lumber V4.2 started",65)

while True:

    check_recall()

    if Player.Weight >= MAX_WEIGHT:
        log("Weight limit reached.",33)
        break

    empty_count = 0
    recall_empty_count = 0

    while empty_count < EMPTY_CONFIRMATIONS:

        result = chop()

        if result == "SUCCESS":
            if empty_count > 0:
                log("Wood found again. Resetting empty confirmations.", 65)
            empty_count = 0
            recall_empty_count = 0
            log("Harvest cycle complete.",65)
            Misc.Pause(250)
            continue

        elif result == "EMPTY":
            empty_count += 1
            recall_empty_count += 1

            log("Empty confirmation %d/%d" % (empty_count, EMPTY_CONFIRMATIONS),55)
            log("Recall counter %d/%d" % (recall_empty_count, RECALL_EMPTY_CONFIRMATIONS),68)

            if recall_empty_count >= RECALL_EMPTY_CONFIRMATIONS:
                log("Recall threshold reached.",33)

                if recall():
                    blocked_positions.clear()
                    empty_count = 0
                    recall_empty_count = 0
                    Misc.Pause(3000)

                continue

            Misc.Pause(300)
            continue

        elif result == "BROKEN":
            log("Replace hatchet.",33)
            Misc.Pause(500)
            break

        elif result == "FAIL":
            log("Harvest timeout.",38)
            # Treat timeout like an empty attempt because
            # the server may simply have finished harvesting.
            empty_count += 1
            Misc.Pause(500)
            continue

        elif result == "STOP":
            log("No hatchet found.",33)
            raise SystemExit

    if empty_count >= EMPTY_CONFIRMATIONS:
        log("Area exhausted. Moving.",65)
        move_next()

log("Stopped.",33)

