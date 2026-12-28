'''Reserved `/api/icpms/...` namespace (Chunk 4.2 placeholder for Phase 6 Agilent 7000 support).'''

from __future__ import annotations

from fastapi import APIRouter

from ...icpms import IMPLEMENTED, INSTRUMENT, TARGET_INSTRUMENT
from ..schemas import ICPMSStatusResponse

router = APIRouter(prefix='/icpms', tags=['icpms'])


@router.get('/status', response_model=ICPMSStatusResponse)
def icpms_status() -> ICPMSStatusResponse:
    '''Status of the reserved ICP-MS instrument namespace.'''
    return ICPMSStatusResponse(
        instrument=INSTRUMENT,
        implemented=IMPLEMENTED,
        target_instrument=TARGET_INSTRUMENT,
        doc_topic='icpms/overview_roadmap',
        message='ICP-MS (Agilent 7000) analysis is planned for Phase 6.',
    )
