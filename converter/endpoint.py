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
    with tempfile.NamedTemporaryFile(dir=docx_dir, suffix=".docx", delete=False) as file:
        temp_path = file.name
        file.write(await docx.read())

    try:
        converted_name, mds_count = docx_to_md_converter.convert(
            root_result_dir,
            imgs_src_base,
            temp_path,
            True,
            output_name=safe_name
        )
        unit_id = post_course_unit(
            course_id, order_in_course, converted_name, mds_count, unit_type
        )
        return {
            "id": unit_id,
            "name": converted_name,
            "mdPath": f"/resources/{converted_name}/mds/start.md",
            "mdsCount": mds_count
        }
    finally:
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
    docx_dir = "/resources/docx"
    os.makedirs(docx_dir, exist_ok=True)
    safe_name = re.sub(r"_+", "_", "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (name or ""))).strip("_")
    source_name = os.path.basename(docx.filename or "upload.docx")
    with tempfile.NamedTemporaryFile(
        dir=docx_dir, suffix=os.path.splitext(source_name)[1] or ".docx", delete=False
    ) as file:
        temp_path = file.name
        file.write(await docx.read())
    try:
        converted_name, mds_count = docx_to_md_converter.convert(
            root_result_dir,
            imgs_src_base,
            temp_path,
            True,
            output_name=safe_name or None
        )
        md_path = f"/resources/{converted_name}/mds/start.md"
        post_course_unit(
            courseId,
            orderInCourse,
            converted_name,
            mds_count,
            lesson_course_unit_type_name
        )
        return {"name": converted_name, "mdPath": md_path, "mdsCount": mds_count}
    finally:
        os.unlink(temp_path)


@app.post("/CreateExerciseInfo")
async def create_exercise_info(
    descDocx: UploadFile = File(...),
    name: str = Form(...)
):
    docx_dir = "/resources/temp_exercise_desc"
    os.makedirs(docx_dir, exist_ok=True)
    temp_path = os.path.join(docx_dir, name + "_temp.docx")
    with open(temp_path, "wb") as f:
        f.write(await descDocx.read())
    unit_dir = os.path.join(exercise_desc_dir, name)
    docx_to_md_converter.convert(
        exercise_desc_dir,
        imgs_src_base,
        temp_path,
        False,
        output_name=name
    )
    mds_dir = os.path.join(unit_dir, "mds")
    return {"status": "ok", "mdsDir": mds_dir}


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
