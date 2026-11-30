from __future__ import annotations

from model_proposed.common import component, field, quantities as qty, state
import ops


class SolveNonhydro(component.Component["SolveNonhydro.Input", "SolveNonhydro.Output"]):
    class Input(state.State):
        rho: field.Field[qty.RhoOnCellK]
        w: field.Field[qty.WOnCellK]
        vn: field.Field[qty.VnOnEdgeK]
        exner: field.Field[qty.ExnerOnCellK]
        theta_v: field.Field[qty.ThetaVOnCellK]
        dtime: float
        ndyn_substeps_var: int
        at_first_substep: bool
        at_last_substep: bool

    class Output(state.State):
        rho: field.Field[qty.RhoOnCellK]
        w: field.Field[qty.WOnCellK]
        vn: field.Field[qty.VnOnEdgeK]
        exner: field.Field[qty.ExnerOnCellK]
        theta_v: field.Field[qty.ThetaVOnCellK]
        vn_traj: field.Field[qty.TimeMeanVnOnEdgeK]
        mass_flx_me: field.Field[qty.HorizontalMassFluxOnEdgeK]
        normal_wind_advective_tendency_predictor: field.Field[qty.NormalWindAdvectiveTendencyOnEdgeK]
        normal_wind_advective_tendency_corrector: field.Field[qty.NormalWindAdvectiveTendencyOnEdgeK]
        theta_v_at_cells_on_half_levels: field.Field[qty.ThetaVOnCellKHalf]

    def run(self, input: Input, output: Output) -> Output:
        if input.at_first_substep:
            ops.compute_advection_in_horizontal_momentum(input.vn, output.normal_wind_advective_tendency_predictor)
        ops.interpolate_to_half_levels(input.theta_v, output.theta_v_at_cells_on_half_levels)
        ops.dycore_step(
            vn_now=input.vn,
            w_now=input.w,
            rho_now=input.rho,
            exner_now=input.exner,
            theta_v_now=input.theta_v,
            vn_new=output.vn,
            w_new=output.w,
            rho_new=output.rho,
            exner_new=output.exner,
            theta_v_new=output.theta_v,
            theta_v_ic=output.theta_v_at_cells_on_half_levels,
            vn_traj=output.vn_traj,
            mass_flx_me=output.mass_flx_me,
            predictor_normal_wind_advective_tendency=output.normal_wind_advective_tendency_predictor,
            corrector_normal_wind_advective_tendency=output.normal_wind_advective_tendency_corrector,
            dtime=input.dtime,
            ndyn_substeps=input.ndyn_substeps_var,
            at_first_substep=input.at_first_substep,
        )
        return output
