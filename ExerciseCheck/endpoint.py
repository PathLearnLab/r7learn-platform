from fastapi import HTTPException, Header
import requests
from fastapi import FastAPI, Body, APIRouter
from pydantic import BaseModel
import os
import glob

import docx_comparer
import xlsx_comparer
import pptx_comparer
import office_info


app = FastAPI()
router = APIRouter()


# correct type_name from db
exercise_course_unit_type_name = "exercise"

# backend API url base; ends with '/'
url_base = "http://r7l-backend:5000/api/"


# current endpoint host
endpoint_host = "0.0.0.0"

# currect endpoint port
endpoint_port = 8000


path_separator = "/"

# uploads of students (backend: POST /resource/upload/temp_exercise) live here as user_<id>_<timestamp>.<ext>
temp_dir_path = "/resources/temp_exercise"
MAX_SOLUTION_BYTES = 20 * 1024 * 1024
SUPPORTED_EXTENSIONS = {"docx": docx_comparer.compare_docx, "xlsx": xlsx_comparer.compare_xlsx, "pptx": pptx_comparer.compare_pptx}
# "1": a file not saved by R7-Office is rejected; default: only reported (the Application field is easy to fake)
REQUIRE_R7_OFFICE = os.environ.get("REQUIRE_R7_OFFICE", "0") == "1"


# path to directory with all of exercises
exercises_dir_path = "/resources/exercises"
exercise_expected_solution_name = "expected"


class ExerciseCreateDTO(BaseModel):
    courseId: int
    orderInCourse: int
    name: str
    expectedSolutionPath: str


class ExerciseCheckDTO(BaseModel):
    courseUnitId: int
    userId: int
    userSolutionPath: str


def post_exercise_course_unit(course_id: int, order_in_course: int, name: str, max_degree: int):
    url = url_base + "CourseUnit/Create"
    payload = {
        "courseId": course_id,
        "orderInCourse": order_in_course,
        "courseUnitTypeName": exercise_course_unit_type_name,
        "name": name,
        "maxDegree": max_degree
    }

    response = requests.post(url, json=payload)
    print("CourseUnit create result:", response.status_code)

    return int(response.json()['id'])


def create_exercise(expected_solution_path: str, course_id: int, order_in_course: int, name: str):
    max_degree = 1

    course_unit_id = post_exercise_course_unit(
        course_id, order_in_course, name, max_degree)

    exercise_dir = exercises_dir_path + path_separator + str(course_unit_id)
    os.makedirs(exercise_dir, exist_ok=False)

    new_expected_solution_path = exercise_dir + \
        path_separator + exercise_expected_solution_name

    expected_solution_file_extension = expected_solution_path.split('.')[-1]
    new_expected_solution_path += '.' + expected_solution_file_extension

    os.rename(expected_solution_path, new_expected_solution_path)
    return course_unit_id


def backend_current_user_id(authorization: str | None) -> int:
    """The authoritative user id: asked from the backend with the caller's own token."""
    if not authorization:
        raise HTTPException(status_code=401, detail={"result": False, "differences": ["Требуется вход в систему"]})
    try:
        r = requests.get(url_base + "User/CurrentUser", headers={"Authorization": authorization}, timeout=10)
    except requests.RequestException:
        raise HTTPException(status_code=503, detail={"result": False, "differences": ["Сервер временно недоступен"]})
    if r.status_code != 200:
        raise HTTPException(status_code=401, detail={"result": False, "differences": ["Сессия недействительна, войдите заново"]})
    return int(r.json()["id"])


def update_course_progress(authorization: str, course_unit_id: int, degree: int) -> bool:
    """The backend takes the user from the JWT, so the caller's token is forwarded (an anonymous call is rejected with 401)."""
    url = url_base + "CourseProgress/Update"
    payload = {"courseUnitId": course_unit_id, "degree": degree}
    response = requests.put(url, json=payload, headers={"Authorization": authorization}, timeout=10)
    print("CourseProgress update result:", response.status_code)
    return response.status_code in (200, 204)


def resolve_user_file(user_id: int, user_solution_path: str) -> str:
    """Only the caller's own upload inside /resources/temp_exercise is accepted (no arbitrary paths)."""
    real = os.path.realpath(user_solution_path)
    base = os.path.realpath(temp_dir_path) + os.sep
    if not real.startswith(base) or not os.path.basename(real).startswith(f"user_{user_id}_"):
        raise HTTPException(status_code=400, detail={"result": False, "differences": ["Некорректный путь к файлу решения"]})
    return real


def check_exercise(course_unit_id: int, user_id: int, user_solution_path: str, authorization: str):
    import logging
    logger = logging.getLogger("exercisecheck")
    extension = user_solution_path.rsplit('.', 1)[-1].lower() if '.' in user_solution_path else ''

    if extension not in SUPPORTED_EXTENSIONS:
        return ["Поддерживаются файлы .docx, .xlsx и .pptx"], False, None

    expected = glob.glob(f"{exercises_dir_path}/{int(course_unit_id)}/{exercise_expected_solution_name}.*")
    if not expected:
        logger.error("Expected solution not found for unit %s", course_unit_id)
        return ["Эталонное решение для этого задания не найдено. Сообщите преподавателю."], False, None
    expected_path = expected[0]
    expected_ext = expected_path.rsplit('.', 1)[-1].lower()
    if expected_ext != extension:
        return [f"Для этого задания нужен файл .{expected_ext}, а загружен .{extension}"], False, None

    if not os.path.isfile(user_solution_path) or os.path.getsize(user_solution_path) > MAX_SOLUTION_BYTES:
        return ["Файл решения не найден или слишком большой"], False, None

    try:
        office_info.check_zip_safe(user_solution_path)
        produced = office_info.produced_by(user_solution_path)
        if REQUIRE_R7_OFFICE and not produced["r7Office"]:
            return ["Файл должен быть создан и сохранён в Р7-Офис"], False, produced
        differences = SUPPORTED_EXTENSIONS[extension](expected_path, user_solution_path)
    except ValueError as e:
        return [str(e)], False, None
    except Exception as e:
        logger.exception("Ошибка сравнения файлов: %s", e)
        return ["Не удалось прочитать файл. Сохраните файл в формате .docx, .xlsx или .pptx и попробуйте снова."], False, None

    degree = int(len(differences) == 0)
    if degree == 1:
        try:
            update_course_progress(authorization, course_unit_id, degree)
        except Exception as e:
            logger.exception("Ошибка обновления прогресса: %s", e)
    return differences, degree == 1, produced


@router.put("/CheckExercise")
def check_user_exrcise(exercise_check_dto: ExerciseCheckDTO, authorization: str | None = Header(default=None)):
    user_id = backend_current_user_id(authorization)
    path = resolve_user_file(user_id, exercise_check_dto.userSolutionPath)
    differences, result, produced = check_exercise(
        course_unit_id=exercise_check_dto.courseUnitId,
        user_id=user_id,
        user_solution_path=path,
        authorization=authorization,
    )
    # `groups`: structured, range-grouped details (xlsx); older clients just read `differences`
    return {"result": result, "differences": list(differences), "groups": getattr(differences, "groups", []), "producedBy": produced}


@router.post("/CreateNewExercise")
async def create_new_exercise(exercise_create_dto: ExerciseCreateDTO):
    return create_exercise(
        expected_solution_path=exercise_create_dto.expectedSolutionPath,
        course_id=exercise_create_dto.courseId,
        order_in_course=exercise_create_dto.orderInCourse,
        name=exercise_create_dto.name
    )

app.include_router(router)
app.include_router(router, prefix="/exercisecheck")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=endpoint_host, port=endpoint_port)
