"""Constants for the Viomi kettle integration."""

DOMAIN = "viomi_kettle"
CONF_TOKEN = "token"
CONF_PRODUCT_ID = "product_id"
DEFAULT_PRODUCT_ID = 1116  # V-SK152 / yunmi.kettle.v7

# Seconds between GATT reads while the kettle is active.
POLL_INTERVAL = 300
# Minimum seconds between connection attempts (also after a mode change).
MIN_RETRY = 45
# Upper bound for the exponential back-off after failed connections.
MAX_BACKOFF = 600

# Keep-warm counts as reached once the water is within this many °C of the
# target, or has warmed up again by REHEAT_RISE °C (heater back on); until then
# the kettle is shown as cooling.
COOLING_MARGIN = 2
REHEAT_RISE = 2

ACTIONS = {0: "idle", 1: "heating", 2: "cooling", 3: "keep_warm"}
MODES = {255: "none", 1: "boil", 2: "keep_warm"}
KEEP_WARM_TYPES = {0: "boil_and_cool", 1: "heat_up"}

KEEP_WARM_TYPE_CODES = {v: k for k, v in KEEP_WARM_TYPES.items()}
MIN_KEEP_WARM_TEMP = 40
MAX_KEEP_WARM_TEMP = 95
MIN_KEEP_WARM_HOURS = 0.5
MAX_KEEP_WARM_HOURS = 12.0
