import shutil
import uuid
import os
import re
import tempfile
import requests
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from pydantic import BaseModel

import docx_to_md_converter

app = FastAPI()

lesson_course_unit_type_name = "lesson"
exercise_course_unit_type_name = "exercise"

url_base = "http://r7l-backend:5000/api/"

endpoint_host = "0.0.0.0"
endpoint_port = 8000

root_result_dir = "/resources"
exercise_desc_dir = "/resources/exercise_desc"

imgs_src_base = "./"

md_serial_number_separator = '-'
docx_to_md_converter.md_serial_number_separator = md_serial_number_separator
path_separator = '/'
docx_to_md_converter.path_separator = path_separator


class LessonCreateDTO(BaseModel):
    courseId: int
    orderInCourse: int
    lessonInfoPath: str


class ExerciseInfoCreateDTO(BaseModel):
    exerciseInfoPath: str
    name: str


def post_course_unit(
    course_id: int,
    order_in_course: int,
    name: str,
    max_degree: int,
    unit_type: str
):
    url = url_base + "CourseUnit/Create"
    payload = {
        "courseId": course_id,
        "orderInCourse": order_in_course,
        "courseUnitTypeName": unit_type,
        "name": name,
        "maxDegree": max_degree
    }
    try:
        response = requests.post(url, json=payload, timeout=(3, 15))
        response.raise_for_status()
        return int(response.json()['id'])
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail="Could not create the course unit in the R7Learn backend"
        ) from error


def create_lesson(lesson_info_path: str, course_id: int, order_in_course: int):
    docx_name, mds_count = docx_to_md_converter.convert(
        root_result_dir, imgs_src_base, lesson_info_path, True)
    max_degree = mds_count
    name = docx_name
    post_course_unit(
        course_id, order_in_course, name, max_degree, lesson_course_unit_type_name
    )


async def create_course_unit_from_upload(
    docx: UploadFile,
    name: str,
    course_id: int,
    order_in_course: int,
    unit_type: str
):
    safe_name = re.sub(r"_+", "_", "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (name or ""))).strip("_")
    if not safe_name:
        raise HTTPException(status_code=422, detail="A valid unit name is required")

    docx_dir = "/resources/docx"
    os.makedirs(docx_dir, exist_ok=True)
    staging_name = "upload_" + uuid.uuid4().hex
    staging_path = os.path.join(root_result_dir, staging_name)

    with tempfile.NamedTemporaryFile(dir=docx_dir, suffix=".docx", delete=False) as file:
        temp_path = file.name
        file.write(await docx.read())

    try:
        _, mds_count = docx_to_md_converter.convert(
            root_result_dir, imgs_src_base, temp_path, True, output_name=staging_name
        )
        unit_id = post_course_unit(
            course_id, order_in_course, safe_name, mds_count, unit_type
        )
        resource_key = str(unit_id)
        final_path = os.path.join(root_result_dir, resource_key)
        if os.path.exists(final_path):
            raise RuntimeError(f"Resource directory already exists: {resource_key}")
        shutil.move(staging_path, final_path)
        return {
            "id": unit_id,
            "name": safe_name,
            "resourceKey": resource_key,
            "mdPath": f"/resources/{resource_key}/mds/start.md",
            "mdsCount": mds_count
        }
    finally:
        if os.path.exists(staging_path):
            shutil.rmtree(staging_path)
        if os.path.exists(temp_path):
            os.unlink(temp_path)

@app.post("/CreateNewLesson")
async def create_new_lesson(lesson_create_dto: LessonCreateDTO):
    create_lesson(lesson_create_dto.lessonInfoPath,
                  lesson_create_dto.courseId, lesson_create_dto.orderInCourse)


@app.post("/CreateLesson")
async def create_lesson_from_upload(
    docx: UploadFile = File(...),
    name: str = Form(...),
    courseId: int = Form(...),
    orderInCourse: int = Form(...)
):
    return await create_course_unit_from_upload(
        docx, name, courseId, orderInCourse, lesson_course_unit_type_name
    )


@app.post("/CreateExercise")
async def create_exercise_from_upload(
    docx: UploadFile = File(...),
    name: str = Form(...),
    courseId: int = Form(...),
    orderInCourse: int = Form(...)
):
    return await create_course_unit_from_upload(
        docx, name, courseId, orderInCourse, exercise_course_unit_type_name
    )


@app.post("/convertDocx")
async def convert_docx(
    docx: UploadFile = File(...),
    courseId: int = Form(...),
    orderInCourse: int = Form(...),
    name: str = Form(None)
):
    return await create_course_unit_from_upload(
        docx, name or os.path.splitext(os.path.basename(docx.filename or "upload"))[0],
        courseId, orderInCourse, lesson_course_unit_type_name
    )


@app.post("/CreateExerciseInfo")
async def create_exercise_info(
    descDocx: UploadFile = File(...),
    name: str = Form(...),
    unitId: int = Form(...)
):
    if unitId <= 0:
        raise HTTPException(status_code=422, detail="Invalid unitId")
    docx_dir = "/resources/temp_exercise_desc"
    os.makedirs(docx_dir, exist_ok=True)
    temp_path = os.path.join(docx_dir, uuid.uuid4().hex + ".docx")
    unit_key = str(unitId)
    unit_dir = os.path.join(exercise_desc_dir, unit_key)
    try:
        with open(temp_path, "wb") as f:
            f.write(await descDocx.read())
        docx_to_md_converter.convert(
            exercise_desc_dir, imgs_src_base, temp_path, False, output_name=unit_key
        )
        return {"status": "ok", "mdsDir": os.path.join(unit_dir, "mds"), "resourceKey": unit_key}
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


@app.get("/api/mdfiles")
def get_md_files(unit: str):
    mds_dir = os.path.join(root_result_dir, unit, "mds")
    if not os.path.isdir(mds_dir):
        mds_dir = os.path.join(exercise_desc_dir, unit, "mds")
        if not os.path.isdir(mds_dir):
            raise HTTPException(status_code=404, detail="Unit not found")
    files = sorted([f for f in os.listdir(mds_dir) if f.endswith(".md")])
    return files


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=endpoint_host, port=endpoint_port)
