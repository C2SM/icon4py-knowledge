"""One tag per quantity; its places on the grid, with the precision at each, are nested aliases."""

from model_proposed.common import field, place, quantity

# fmt: off
class Rho(quantity.Quantity, standard_name="air_density", units="kg m-3", long_name="density"):
    type CellK = field.Field[Rho, place.CellK, field.WP]

class W(quantity.Quantity, standard_name="upward_air_velocity", units="m s-1", long_name="vertical air velocity component"):
    type CellK = field.Field[W, place.CellK, field.WP]

class Vn(quantity.Quantity, standard_name="normal_velocity", units="m s-1", long_name="velocity normal to edge"):
    type EdgeK = field.Field[Vn, place.EdgeK, field.WP]
    type EdgeKHalf = field.Field[Vn, place.EdgeKHalf, field.VP]

class TimeMeanVn(quantity.Quantity, units="m s-1", long_name="velocity normal to edge averaged over the dynamics substeps (vn_traj)"):
    type EdgeK = field.Field[TimeMeanVn, place.EdgeK, field.WP]

class Exner(quantity.Quantity, standard_name="dimensionless_exner_function", units="1", long_name="exner function"):
    type CellK = field.Field[Exner, place.CellK, field.WP]

class ThetaV(quantity.Quantity, standard_name="virtual_potential_temperature", units="K", long_name="virtual potential temperature"):
    type CellK = field.Field[ThetaV, place.CellK, field.WP]
    type CellKHalf = field.Field[ThetaV, place.CellKHalf, field.WP]

class Qv(quantity.Quantity, standard_name="specific_humidity", units="1", long_name="ratio of water vapor mass to total moist air parcel mass"):
    type CellK = field.Field[Qv, place.CellK, field.WP]

class Qc(quantity.Quantity, standard_name="specific_cloud_content", units="1", long_name="ratio of cloud water mass to total moist air parcel mass"):
    type CellK = field.Field[Qc, place.CellK, field.WP]

class U(quantity.Quantity, standard_name="eastward_wind", units="m s-1", long_name="eastward wind component"):
    type CellK = field.Field[U, place.CellK, field.WP]

class Temperature(quantity.Quantity, standard_name="air_temperature", units="K", long_name="air temperature"):
    type CellK = field.Field[Temperature, place.CellK, field.WP]

class HorizontalMassFlux(quantity.Quantity, units="kg m-2 s-1", long_name="horizontal mass flux"):
    type EdgeK = field.Field[HorizontalMassFlux, place.EdgeK, field.WP]

class NormalWindAdvectiveTendency(quantity.Tendency, units="m s-2", long_name="advective tendency of normal wind, including the Coriolis force"):
    type EdgeK = field.Field[NormalWindAdvectiveTendency, place.EdgeK, field.VP]

class PrecipitationFlux(quantity.Quantity, standard_name="precipitation_flux", units="kg m-2 s-1", long_name="precipitation flux"):
    type CellK = field.Field[PrecipitationFlux, place.CellK, field.WP]

class SensibleHeatFlux(quantity.Quantity, standard_name="surface_upward_sensible_heat_flux", units="W m-2", long_name="sensible heat flux at the surface"):
    type Cell = field.Field[SensibleHeatFlux, place.Cell, field.WP]

class TendencyOfTemperature(quantity.Tendency, standard_name="tendency_of_air_temperature", units="K s-1", long_name="tendency of air temperature"):
    type CellK = field.Field[TendencyOfTemperature, place.CellK, field.WP]

class TendencyOfU(quantity.Tendency, standard_name="tendency_of_eastward_wind", units="m s-2", long_name="tendency of eastward wind"):
    type CellK = field.Field[TendencyOfU, place.CellK, field.WP]

class TendencyOfVn(quantity.Tendency, units="m s-2", long_name="tendency of velocity normal to edge"):
    type EdgeK = field.Field[TendencyOfVn, place.EdgeK, field.WP]

class TendencyOfQv(quantity.Tendency, standard_name="tendency_of_specific_humidity", units="s-1", long_name="tendency of ratio of water vapor mass to total moist air parcel mass"):
    type CellK = field.Field[TendencyOfQv, place.CellK, field.WP]

class TendencyOfQc(quantity.Tendency, standard_name="tendency_of_specific_cloud_content", units="s-1", long_name="tendency of ratio of cloud water mass to total moist air parcel mass"):
    type CellK = field.Field[TendencyOfQc, place.CellK, field.WP]
# fmt: on
