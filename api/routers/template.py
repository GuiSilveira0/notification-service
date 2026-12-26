from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status

from api.dependencies import (
    get_create_template_use_case,
    get_delete_template_use_case,
    get_get_template_use_case,
    get_list_templates_use_case,
    get_update_template_use_case,
)
from api.schemas.template import CreateTemplateRequest, TemplateSchema, UpdateTemplateRequest
from application.dto.template import CreateTemplateCommand, UpdateTemplateCommand
from application.exceptions import TemplateAlreadyExists, TemplateNotFound, TemplateRenderError
from application.usecases.templates import (
    CreateTemplateUseCase,
    DeleteTemplateUseCase,
    GetTemplateUseCase,
    ListTemplatesUseCase,
    UpdateTemplateUseCase,
)

router = APIRouter(prefix="/api/v1/templates", tags=["templates"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=TemplateSchema)
async def create_template(
    body: CreateTemplateRequest,
    use_case: CreateTemplateUseCase = Depends(get_create_template_use_case),
):
    try:
        details = await use_case.execute(CreateTemplateCommand(**body.model_dump()))
    except (ValueError, TemplateRenderError) as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    except TemplateAlreadyExists as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))

    return TemplateSchema.from_details(details)


@router.get("", response_model=list[TemplateSchema])
async def list_templates(use_case: ListTemplatesUseCase = Depends(get_list_templates_use_case)):
    return [TemplateSchema.from_details(details) for details in await use_case.execute()]


@router.get("/{template_id}", response_model=TemplateSchema)
async def get_template(
    template_id: UUID,
    use_case: GetTemplateUseCase = Depends(get_get_template_use_case),
):
    try:
        details = await use_case.execute(template_id)
    except TemplateNotFound as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))

    return TemplateSchema.from_details(details)


@router.put("/{template_id}", response_model=TemplateSchema)
async def update_template(
    template_id: UUID,
    body: UpdateTemplateRequest,
    use_case: UpdateTemplateUseCase = Depends(get_update_template_use_case),
):
    try:
        command = UpdateTemplateCommand(template_id=template_id, **body.model_dump())
        details = await use_case.execute(command)
    except (ValueError, TemplateRenderError) as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    except TemplateNotFound as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    except TemplateAlreadyExists as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))

    return TemplateSchema.from_details(details)


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    template_id: UUID,
    use_case: DeleteTemplateUseCase = Depends(get_delete_template_use_case),
):
    try:
        await use_case.execute(template_id)
    except TemplateNotFound as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))

    return Response(status_code=status.HTTP_204_NO_CONTENT)
