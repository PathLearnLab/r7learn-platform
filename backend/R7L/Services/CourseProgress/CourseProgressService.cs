using Microsoft.EntityFrameworkCore;
using R7L.DTO.CourseProgress;
using R7L.Models;

namespace R7L.Services.CourseProgress;

public class CourseProgressService : ICourseProgressService
{
    private readonly AppDbContext _context;


    public CourseProgressService(AppDbContext context)
    {
        _context = context;
    }


    public async Task<List<UserCourseUnit>> GetUserCourseProgress(int courseId, int userId)
    {
        List<int> courseUnitsIds = await GetAllCourseUnitsIds(courseId);

        List<UserCourseUnit> userCourseUnitsProgress = await _context.UserCourseUnits
            .Where(ucu => ucu.UserId == userId
                          && courseUnitsIds.Contains(ucu.CourseUnitId))
            .ToListAsync();

        return userCourseUnitsProgress;
    }

    public async Task<List<CourseUnitProgressReadDTO>> GetUserCourseProgressInReadDTOs(int courseId, int userId)
    {
        var units = await _context.CourseUnits
            .Where(cu => cu.CourseId == courseId && !cu.IsDeleted)
            .Select(cu => new { cu.Id, TypeName = cu.CourseUnitType.Name })
            .ToListAsync();
        var unitIds = units.Select(u => u.Id).ToList();

        var rows = await _context.UserCourseUnits
            .Where(ucu => ucu.UserId == userId && unitIds.Contains(ucu.CourseUnitId))
            .ToListAsync();
        var pages = await _context.UserCourseUnitPages
            .Where(p => p.UserId == userId && unitIds.Contains(p.CourseUnitId))
            .ToListAsync();

        var result = new List<CourseUnitProgressReadDTO>();
        foreach (var unit in units)
        {
            var unitPages = pages.Where(p => p.CourseUnitId == unit.Id).OrderBy(p => p.PageIndex).ToList();
            var row = rows.FirstOrDefault(r => r.CourseUnitId == unit.Id);
            bool isLesson = IsLesson(unit.TypeName);
            if (row is null && unitPages.Count == 0) continue;

            // Lessons: degree is derived from validated page completions, never from a client-supplied number.
            int degree = isLesson ? unitPages.Count(p => p.Completed) : row?.Degree ?? 0;
            result.Add(new CourseUnitProgressReadDTO(unit.Id, degree)
            {
                Pages = unitPages
                    .Select(p => new PageProgressDTO
                    {
                        PageIndex = p.PageIndex,
                        ActiveSeconds = p.ActiveSeconds,
                        Completed = p.Completed
                    })
                    .ToList()
            });
        }

        return result;
    }

    public async Task UpdateCourseUnitUserProgress(CourseUnitProgressUpdateDTO progressUpdateDTO)
    {
        int courseUnitId = progressUpdateDTO.CourseUnitId;
        int userId = progressUpdateDTO.UserId;

        var unit = await _context.CourseUnits
            .Where(cu => cu.Id == courseUnitId && !cu.IsDeleted)
            .Select(cu => new { cu.MaxDegree, TypeName = cu.CourseUnitType.Name })
            .FirstOrDefaultAsync();
        if (unit is null)
            throw new InvalidOperationException("Раздел не найден");
        if (IsLesson(unit.TypeName))
            throw new InvalidOperationException("Прогресс лекции считается автоматически по времени чтения");

        progressUpdateDTO.Degree = Math.Clamp(progressUpdateDTO.Degree, 0, Math.Max(unit.MaxDegree, 0));

        UserCourseUnit? courseUnit = await _context.UserCourseUnits
            .FirstOrDefaultAsync(ucu => ucu.CourseUnitId == courseUnitId
                                        && ucu.UserId == userId);

        if (courseUnit is null)
        {
            await CreateCourseUnitUserProgress(progressUpdateDTO);
            return;
        }

        courseUnit.Degree = progressUpdateDTO.Degree;
        await _context.SaveChangesAsync();
    }

    // A page needs at least this much active time and this much of it on screen to count as read.
    private const int MinRequiredSeconds = 8;
    private const int MaxRequiredSeconds = 120;
    private const double MinCoverage = 0.5;
    private const int MaxCreditPerPing = 60;

    public async Task<PagePingResultDTO> RecordPageActivity(PagePingDTO ping)
    {
        var unit = await _context.CourseUnits
            .Where(cu => cu.Id == ping.CourseUnitId && !cu.IsDeleted)
            .Select(cu => new { cu.MaxDegree, TypeName = cu.CourseUnitType.Name })
            .FirstOrDefaultAsync();
        if (unit is null)
            throw new InvalidOperationException("Раздел не найден");
        if (!IsLesson(unit.TypeName))
            throw new InvalidOperationException("Постраничный прогресс есть только у лекций");
        if (ping.PageIndex < 0 || ping.PageIndex >= unit.MaxDegree)
            throw new InvalidOperationException("Такой страницы нет в лекции");

        var now = DateTime.UtcNow;
        var page = await _context.UserCourseUnitPages.FirstOrDefaultAsync(p =>
            p.UserId == ping.UserId && p.CourseUnitId == ping.CourseUnitId && p.PageIndex == ping.PageIndex);

        if (page is null)
        {
            page = new UserCourseUnitPage
            {
                UserId = ping.UserId,
                CourseUnitId = ping.CourseUnitId,
                PageIndex = ping.PageIndex,
                FirstOpenedAt = now,
                LastPingAt = now
            };
            _context.UserCourseUnitPages.Add(page);
        }

        if (!page.Completed)
        {
            // Credit never exceeds the wall-clock time since the previous ping, so the counter cannot be inflated.
            double elapsed = Math.Max(0, (now - page.LastPingAt).TotalSeconds);
            int credit = (int)Math.Min(Math.Min(ping.ActiveSeconds, MaxCreditPerPing), Math.Floor(elapsed) + 1);
            if (page.Id == 0) credit = 0; // the opening ping carries no time
            page.ActiveSeconds += Math.Max(credit, 0);
            page.LastPingAt = now;

            int required = Math.Clamp(ping.RequiredSeconds, MinRequiredSeconds, MaxRequiredSeconds);
            double coverage = Math.Clamp(ping.Coverage, 0, 1);
            if (page.ActiveSeconds >= required && coverage >= MinCoverage)
            {
                page.Completed = true;
                page.CompletedAt = now;
            }
        }

        await _context.SaveChangesAsync();

        int degree = await _context.UserCourseUnitPages.CountAsync(p =>
            p.UserId == ping.UserId && p.CourseUnitId == ping.CourseUnitId && p.Completed);

        // Keep the legacy user_course_unit row in sync for old consumers.
        var row = await _context.UserCourseUnits.FirstOrDefaultAsync(ucu =>
            ucu.UserId == ping.UserId && ucu.CourseUnitId == ping.CourseUnitId);
        if (row is null)
        {
            _context.UserCourseUnits.Add(new UserCourseUnit
            {
                UserId = ping.UserId,
                CourseUnitId = ping.CourseUnitId,
                Degree = degree
            });
        }
        else if (row.Degree != degree)
        {
            row.Degree = degree;
        }

        await _context.SaveChangesAsync();

        return new PagePingResultDTO
        {
            CourseUnitId = ping.CourseUnitId,
            PageIndex = ping.PageIndex,
            Completed = page.Completed,
            ActiveSeconds = page.ActiveSeconds,
            Degree = degree
        };
    }

    public async Task<ProgressSummaryDTO> GetSummary(int userId)
    {
        var units = await _context.CourseUnits
            .Where(cu => !cu.IsDeleted)
            .Select(cu => new { cu.Id, cu.CourseId, cu.MaxDegree, TypeName = cu.CourseUnitType.Name })
            .ToListAsync();

        var degrees = await _context.UserCourseUnits
            .Where(u => u.UserId == userId)
            .Select(u => new { u.CourseUnitId, u.Degree })
            .ToListAsync();
        var degreeByUnit = degrees.GroupBy(d => d.CourseUnitId).ToDictionary(g => g.Key, g => g.Max(x => x.Degree));

        var completedPages = await _context.UserCourseUnitPages
            .Where(p => p.UserId == userId && p.Completed)
            .GroupBy(p => p.CourseUnitId)
            .Select(g => new { UnitId = g.Key, Count = g.Count() })
            .ToListAsync();
        var pagesByUnit = completedPages.ToDictionary(x => x.UnitId, x => x.Count);

        var summary = new ProgressSummaryDTO();
        var doneByCourse = new Dictionary<int, (int done, int total)>();

        foreach (var unit in units)
        {
            bool done;
            if (IsLesson(unit.TypeName))
            {
                int read = Math.Min(pagesByUnit.GetValueOrDefault(unit.Id), unit.MaxDegree);
                summary.PagesRead += read;
                summary.PagesTotal += unit.MaxDegree;
                done = unit.MaxDegree > 0 && read >= unit.MaxDegree;
                Count(summary.Lessons, done);
            }
            else if (unit.TypeName.ToLower() == "test")
            {
                done = degreeByUnit.ContainsKey(unit.Id); // a submitted attempt exists
                Count(summary.Tests, done);
            }
            else
            {
                done = unit.MaxDegree > 0 && degreeByUnit.GetValueOrDefault(unit.Id) >= unit.MaxDegree;
                Count(summary.Exercises, done);
            }

            var cur = doneByCourse.GetValueOrDefault(unit.CourseId);
            doneByCourse[unit.CourseId] = (cur.done + (done ? 1 : 0), cur.total + 1);
        }

        foreach (var c in doneByCourse.Values)
        {
            summary.Courses.Total++;
            if (c.total > 0 && c.done == c.total) summary.Courses.Done++;
        }

        return summary;
    }

    private static void Count(ProgressCounterDTO counter, bool done)
    {
        counter.Total++;
        if (done) counter.Done++;
    }

    private static bool IsLesson(string typeName) => typeName.ToLower() == "lesson";

    private async Task CreateCourseUnitUserProgress(CourseUnitProgressUpdateDTO progressUpdateDTO)
    {
        var newUserCourseUnit = _context.CreateProxy<Models.UserCourseUnit>();

        newUserCourseUnit.CourseUnitId = progressUpdateDTO.CourseUnitId;
        newUserCourseUnit.UserId = progressUpdateDTO.UserId;
        newUserCourseUnit.Degree = progressUpdateDTO.Degree;

        await _context.UserCourseUnits.AddAsync(newUserCourseUnit);
        await _context.SaveChangesAsync();
    }

    private async Task<List<int>> GetAllCourseUnitsIds(int courseId)
    {
        return await _context.CourseUnits
            .Where(cu => cu.CourseId == courseId)
            .Select(cu => cu.Id)
            .ToListAsync();
    }
}
