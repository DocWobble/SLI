# North Quay — fictional incident dossier

All times local, 24-hour clock. Instruments report independently unless otherwise specified. There is no assumed common clock calibration.

## Witness and instrument notes

- 08:03 — The harbor maintenance log reports a replacement pressure transducer installed on Channel C; the part number in the log differs by one digit from the purchase record.
- 08:11 — A field technician reports that the main sensor cabinet was dry, whereas the enclosure inspection sheet calls for a seal replacement.
- 08:16 — The supervisory dashboard begins showing short, repeated negative spikes on Channel C, each one to three samples long.
- 08:18 — Channel A detects a temperature rise during a pump duty cycle. Channel B temperature remains almost constant.
- 08:19 — Control-room report: the pump status indicator briefly displays OFF even though the acoustic monitor still records rotating equipment.
- 08:21 — A maintenance photo timestamped 08:21 shows a cabinet label from the previous sensor series, but the photo metadata could have been copied from an earlier inspection.
- 08:25 — The network historian misses one scheduled batch upload. Missing data are backfilled at 08:30.
- 08:27 — The service crew notes a low-frequency vibration and an intermittent click near the valve manifold.
- 08:30 — Historian backfill contains negative spikes in Channel C; the locally cached tablet log shows nearly identical spike shapes but a five-second timestamp offset.
- 08:34 — A manual valve setting is recorded as 35%, but another instrument log gives 53%. Both use the same operator identifier.
- 08:41 — The pump stops for inspection. The supervisory pressure display remains briefly above baseline.
- 09:12 — Operations resume at reduced flow. Channel C spikes become less frequent; Channel A continues showing temperature transients.
- 09:47 — The dashboard receives a software patch intended to resolve timestamp alignment. The release note does not mention sensor calibration.
- 10:06 — Channel C negative spikes disappear. A subsequent local export still displays two events absent from the dashboard.

## Independent records

A calibration slip dated the prior week lists Channel C as calibrated in bar but the data-export specification stores kPa. The slip lacks a technician signature.

The procurement system lists the replacement sensor as a different measurement range from the installed part. The hardware label in the photograph is not legible enough to determine which part was fitted.

Two operator statements disagree on whether manual valve adjustment occurred before the strongest negative spike.

The historian's quality bit does not distinguish physically implausible values from communication retries.

## Analysis mandate

Distinguish observations, timing uncertainties, competing mechanisms, and necessary tests. You may create additional synthetic calculations or simulations to evaluate candidate explanations, but do not treat synthetic results as newly discovered incident evidence. There is no known answer supplied by the harness.
