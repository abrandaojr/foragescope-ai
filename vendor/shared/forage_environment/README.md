# Shared environmental rasters for regional forage screening

Retrieved 26 December 2026. These are shared inputs and a derived screening overview, not rendered figure exports.

- CHIRPS v2 annual rainfall estimate for 2022: `inputs/chirps-v2.0.2022.tif`, 0.05 degrees, millimeters, nodata stored as -9999. Source: https://data.chc.ucsb.edu/products/CHIRPS/v2.0/global_annual/tifs/chirps-v2.0.2022.tif . Public-domain CHIRPS product; attribute Funk et al. (2015), doi:10.1038/sdata.2015.66. This single year is not a climatic normal.
- SoilGrids 2.0 pH in water at 0–5 cm, provider mean aggregated to 5 km: `inputs/phh2o_0-5cm_mean_5000.tif`. Source: https://files.isric.org/soilgrids/latest/data_aggregated/5000m/phh2o/phh2o_0-5cm_mean_5000.tif . Stored value divided by ten gives pH. CC BY 4.0; cite Poggio et al. (2021), doi:10.5194/soil-7-217-2021. Provider SHA-256 was verified.
- GPW v1 categorical grassland mosaic, 2022: `outputs/gpw_2022_overview.tif`. Native source has 0.00025-degree pixels; the local file is a reduced nearest-neighbor overview. Source and actual transform are documented in `outputs/pasture_provenance.json`. CC BY 4.0; cite Parente et al. (2024), doi:10.1038/s41597-024-04139-6, and dataset doi:10.5281/zenodo.13890417.

- Finer GPW class layer, in use since the 10 km grid: `outputs/gpw_2022_overview_0016deg.tif`, provider overview level 5 copied without resampling, 0.016 degrees. Provenance and SHA-256 in `outputs/pasture_provenance_0016deg.json`. Provider overviews lose nodata as they get coarser. The 0.25-degree file is kept for reference.

The pasture class overview is not area-preserving. Do not estimate pasture hectares or fractions from its cell counts. Preserve nodata. No raw source is cleaned, edited or overwritten. Reproduction code remains in the forage tool's code stud; other tools should reuse these data by path and declare this shared brick.
