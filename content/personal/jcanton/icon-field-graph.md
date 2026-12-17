---
title: ICON field graph
author: jcanton
tags: [fields, dycore, diffusion, tracer_advection, aes, tmx, jsbach, halo-exchange, icon-fortran, reference]
created: 2026-12-17
status: draft
---

> **TL;DR** [A searchable page](https://c2sm.github.io/icon-field-graph/) that
> shows which process of an ICON time step writes a field, which ones read it,
> and in what order.

It covers the atmosphere with AES physics: dynamical core, diffusion, tracer
advection, graupel microphysics, RTE+RRTMGP, tmx, the surface scheme, JSBACH (as
one process) and the energy budget. Only fields that change during time stepping
and diagnostics computed for output are included. Each field has a short
description, its halo exchanges and links to the lines in the Fortran code.

The graph is extracted from the public release `icon-2026.10-public` and can be
rebuilt from any ICON checkout. Code, data and limits are in
[C2SM/icon-field-graph](https://github.com/C2SM/icon-field-graph).

## Relation to existing ideas

- [[personal/jcanton/model-state/model-state|Model state]]: the graph lists who
  writes and reads each field in Fortran ICON, which is what the input and output
  declarations of components have to reproduce.
- [[personal/jcanton/jsbach-port/jsbach-port|JSBACH port]]: has the catalogue of
  fields inside JSBACH, the graph only has the ones exchanged with the
  atmosphere.
