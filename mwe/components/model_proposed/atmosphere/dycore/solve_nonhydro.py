from __future__ import annotations

from model_proposed.common import component, quantities as qty, state
import ops


class SolveNonhydro(component.Component["SolveNonhydro.Input", "SolveNonhydro.Output"]):
    class Input(state.State):
        rho: qty.Rho.CellK
        w: qty.W.CellK
        vn: qty.Vn.EdgeK
        exner: qty.Exner.CellK
        theta_v: qty.ThetaV.CellK
        dtime: float
        ndyn_substeps_var: int
        at_first_substep: bool
        at_last_substep: bool

    class Output(state.State):
        rho: qty.Rho.CellK
        w: qty.W.CellK
        vn: qty.Vn.EdgeK
        exner: qty.Exner.CellK
        theta_v: qty.ThetaV.CellK
        vn_traj: qty.TimeMeanVn.EdgeK
        mass_flx_me: qty.HorizontalMassFlux.EdgeK
        normal_wind_advective_tendency_predictor: qty.NormalWindAdvectiveTendency.EdgeK
        normal_wind_advective_tendency_corrector: qty.NormalWindAdvectiveTendency.EdgeK
        theta_v_at_cells_on_half_levels: qty.ThetaV.CellKHalf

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
