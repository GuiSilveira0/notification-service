from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from api.dependencies import (
    get_cancel_notification_use_case,
    get_get_notification_use_case,
    get_retry_notification_use_case,
    get_send_notification_use_case,
)
from api.schemas.notification import (
    NotificationDetailsSchema,
    NotificationResponseSchema,
    SendNotificationRequest,
)
from application.dto.send_notification import SendNotificationCommand
from application.exceptions import (
    InvalidNotificationState,
    NotificationNotFound,
    TemplateNotFound,
    TemplateRenderError,
)
from application.usecases.cancel_notification import CancelNotificationUseCase
from application.usecases.get_notification import GetNotificationUseCase
from application.usecases.retry_notification import RetryNotificationUseCase
from application.usecases.send_notification import SendNotificationUseCase

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=NotificationResponseSchema,
)
async def send_notification(
    body: SendNotificationRequest,
    use_case: SendNotificationUseCase = Depends(get_send_notification_use_case),
):
    try:
        command = SendNotificationCommand(**body.model_dump())
        response = await use_case.execute(command)
    except (ValueError, TemplateRenderError) as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    except TemplateNotFound as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))

    return NotificationResponseSchema(
        id=response.id,
        status=response.status,
        channel=response.channel,
        created_at=response.created_at,
    )


@router.get("/{notification_id}", response_model=NotificationDetailsSchema)
async def get_notification(
    notification_id: UUID,
    use_case: GetNotificationUseCase = Depends(get_get_notification_use_case),
):
    try:
        details = await use_case.execute(notification_id)
    except NotificationNotFound as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))

    return NotificationDetailsSchema.from_details(details)


@router.post("/{notification_id}/cancel", response_model=NotificationDetailsSchema)
async def cancel_notification(
    notification_id: UUID,
    use_case: CancelNotificationUseCase = Depends(get_cancel_notification_use_case),
):
    try:
        details = await use_case.execute(notification_id)
    except NotificationNotFound as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    except InvalidNotificationState as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))

    return NotificationDetailsSchema.from_details(details)


@router.post(
    "/{notification_id}/retry",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=NotificationDetailsSchema,
)
async def retry_notification(
    notification_id: UUID,
    use_case: RetryNotificationUseCase = Depends(get_retry_notification_use_case),
):
    try:
        details = await use_case.execute(notification_id)
    except NotificationNotFound as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    except InvalidNotificationState as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))

    return NotificationDetailsSchema.from_details(details)
