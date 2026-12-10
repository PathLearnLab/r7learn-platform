using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using R7L.DTO.CourseUnit;
using R7L.Models;
using R7L.Services.CourseUnit;

namespace R7L.Controllers;

[Route("api/[controller]")]
[ApiController]
public class CourseUnitController : Controller
{
    private readonly ICourseUnitService _service;

    public CourseUnitController(ICourseUnitService courseUnitService)
    {
        _service = courseUnitService;
    }

    [HttpPost("Create")]
    public async Task<ActionResult<CourseUnitReadDTO>> CreateCourseUnit(
        [FromBody] CourseUnitCreateDTO createDTO)
    {
        CourseUnit createdCourseUnit = await _service.CreateCourseUnit(createDTO);
        var createdCourseUnitReadDTO = new CourseUnitReadDTO(createdCourseUnit);

        return Ok(createdCourseUnitReadDTO);
    }

    [Authorize(Roles = "admin")]
    [HttpPut]
    public async Task<ActionResult> UpdateCourseUnit([FromBody] CourseUnitUpdateDTO updateDTO)
    {
        try
        {
            await _service.UpdateCourseUnit(updateDTO);
        }
        catch (Exception ex)
        {
            return BadRequest(new { message = ex.Message });
        }

        return NoContent();
    }

    [Authorize(Roles = "admin")]
    [HttpPatch("{courseUnitId:int}/{newOrderInCourse:int}")]
    public async Task<ActionResult> ChangeCourseUnitOrderInCourse(int courseUnitId,
        int newOrderInCourse)
    {
        await _service.ChangeCourseUnitOrderInCourse(courseUnitId, newOrderInCourse);
        return NoContent();
    }

    [Authorize(Roles = "admin")]
    [HttpDelete("{courseUnitId:int}")]
    public async Task<ActionResult> DeleteCourseUnit(int courseUnitId)
    {
        await _service.DeleteCourseUnit(courseUnitId);
        return NoContent();
    }
}
