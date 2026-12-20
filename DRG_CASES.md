# T-05 respiratory cases

The 20 synthetic adult inpatient encounters in data/drg_cases.csv have one principal diagnosis, no secondary diagnoses, no procedures and no special grouping conditions. They exercise the final-code grouping function. Each row records the CMS manual page used for its expected result. No external grouper or instructor-supplied answer file was used.

The two releases have the same mappings for these selected diagnoses. Ten encounters fall on each side of the October 2025 fiscal boundary. A separate test uses J18.9 on both dates to verify the version switch. A missing procedure still fails for diagnoses outside this subset. The four older procedure examples remain limited to FY2025-APR. The audit uses the discharge date to select the FY2025 correction notice in `data/ms-drg/fy2025_apr/` or the FY2026 final rule in `data/ms-drg/fy2026_oct/`.

## CMS MS-DRG Definitions Manual, MDC 04

| DRG | FY2025-APR, v42.1 | FY2026-OCT, v43.0 |
|---|---|---|
| 192 | [P0109](https://www.cms.gov/icd10m/fy2025-version42.1-fullcode-cms/fullcode_cms/P0109.html) | [P0108](https://www.cms.gov/icd10m/FY2026-fr-v43-fullcode-cms/fullcode_cms/P0108.html) |
| 195 | [P0110](https://www.cms.gov/icd10m/fy2025-version42.1-fullcode-cms/fullcode_cms/P0110.html) | [P0109](https://www.cms.gov/icd10m/FY2026-fr-v43-fullcode-cms/fullcode_cms/P0109.html) |
| 203 | [P0113](https://www.cms.gov/icd10m/fy2025-version42.1-fullcode-cms/fullcode_cms/P0113.html) | [P0112](https://www.cms.gov/icd10m/FY2026-fr-v43-fullcode-cms/fullcode_cms/P0112.html) |
| 204 | [P0114](https://www.cms.gov/icd10m/fy2025-version42.1-fullcode-cms/fullcode_cms/P0114.html) | [P0113](https://www.cms.gov/icd10m/FY2026-fr-v43-fullcode-cms/fullcode_cms/P0113.html) |

Run from the project root with the virtual environment activated.

    python -m pytest coding/tests/test_drg_known_cases.py -v

These narrow examples are for training. They do not validate a full MS-DRG grouper or clinical billing decisions.
