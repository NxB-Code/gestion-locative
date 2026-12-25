"""Documentation retirée de la version publique."""
from flask import Blueprint

bp = Blueprint('locatif', __name__)

from . import revisions        # noqa: F401, E402
from . import avis             # noqa: F401, E402
from . import regularisations  # noqa: F401, E402
from . import regularisations_guide  # noqa: F401, E402
from . import regularisation_paiement  # noqa: F401, E402
from . import depot_virement  # noqa: F401, E402
from . import relances         # noqa: F401, E402
from . import dg               # noqa: F401, E402
from . import contentieux      # noqa: F401, E402
from . import indices          # noqa: F401, E402
from . import rapports         # noqa: F401, E402
from . import tva_geste        # noqa: F401, E402
