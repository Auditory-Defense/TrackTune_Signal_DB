"""Build FCC ULS / RadioReference lookup URLs for a candidate frequency.

No API key required. Given a frequency (and optionally state/county), this
module returns ready-to-open URLs for the authoritative US allocation and
licensee databases. Use this to research an interferer candidate before
promoting it to ``known_sources``.
"""

from __future__ import annotations

import urllib.parse
import webbrowser
from dataclasses import dataclass


# FCC ULS Advanced License Search — frequency bounds are entered in MHz.
_FCC_ULS_ADVANCED = "https://wireless2.fcc.gov/UlsApp/UlsSearch/searchAdvanced.jsp"
# FCC ULS License Search — accepts ?searchFrequencyLower/Upper via GET.
_FCC_ULS_SEARCH = "https://wireless2.fcc.gov/UlsApp/UlsSearch/searchLicense.jsp"
# RadioReference frequency-lookup tool (public).
_RR_FREQ_LOOKUP = "https://www.radioreference.com/apps/db/?action=freq"
# Public NFM allocation reference pages.
_FCC_FREQ_TABLE = "https://www.fcc.gov/engineering-technology/policy-and-rules-division/general/radio-spectrum-allocation"


@dataclass
class ResearchLinks:
    freq_mhz: float
    state: str | None
    county: str | None
    window_khz: float
    fcc_uls_license_search: str
    fcc_uls_advanced: str
    radio_reference: str
    fcc_allocation_chart: str

    def as_list(self) -> list[tuple[str, str]]:
        return [
            ("FCC ULS License Search", self.fcc_uls_license_search),
            ("FCC ULS Advanced Search", self.fcc_uls_advanced),
            ("RadioReference Frequency Lookup", self.radio_reference),
            ("FCC Spectrum Allocation Chart", self.fcc_allocation_chart),
        ]


def build_links(
    freq_mhz: float,
    *,
    window_khz: float = 12.5,
    state: str | None = None,
    county: str | None = None,
) -> ResearchLinks:
    """Return research URLs pre-filled for ``freq_mhz``.

    ``window_khz`` widens the ULS lower/upper bounds around the center
    frequency so the FCC search catches adjacent-channel licensees.
    """
    half = (window_khz / 1000.0) / 2.0
    lower_mhz = max(0.0, freq_mhz - half)
    upper_mhz = freq_mhz + half

    uls_params = {
        "searchFrequencyLower": f"{lower_mhz:.6f}",
        "searchFrequencyUpper": f"{upper_mhz:.6f}",
    }
    if state:
        uls_params["state"] = state.upper()
    if county:
        uls_params["county"] = county

    fcc_uls_license_search = (
        f"{_FCC_ULS_SEARCH}?{urllib.parse.urlencode(uls_params)}"
    )
    fcc_uls_advanced = (
        f"{_FCC_ULS_ADVANCED}?{urllib.parse.urlencode(uls_params)}"
    )

    rr_params = {"freq": f"{freq_mhz:.4f}"}
    if state:
        rr_params["stid"] = state.upper()
    radio_reference = f"{_RR_FREQ_LOOKUP}&{urllib.parse.urlencode(rr_params)}"

    return ResearchLinks(
        freq_mhz=freq_mhz,
        state=state,
        county=county,
        window_khz=window_khz,
        fcc_uls_license_search=fcc_uls_license_search,
        fcc_uls_advanced=fcc_uls_advanced,
        radio_reference=radio_reference,
        fcc_allocation_chart=_FCC_FREQ_TABLE,
    )


def open_links(links: ResearchLinks) -> int:
    """Open all research URLs in the default browser. Returns count opened."""
    opened = 0
    for _, url in links.as_list():
        if webbrowser.open(url, new=2):
            opened += 1
    return opened
