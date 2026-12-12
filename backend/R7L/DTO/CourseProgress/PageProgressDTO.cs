using System.ComponentModel.DataAnnotations;

namespace R7L.DTO.CourseProgress;

/// <summary>Reading heartbeat sent by the viewer. UserId always comes from the JWT.</summary>
public class PagePingDTO
{
    [Required]
    public int CourseUnitId { get; set; }

    [Range(0, 10000)]
    public int PageIndex { get; set; }

    /// <summary>Visible, active seconds since the previous ping.</summary>
    [Range(0, 600)]
    public int ActiveSeconds { get; set; }

    /// <summary>Seconds the client considers enough for this page (estimated from its length).</summary>
    [Range(0, 3600)]
    public int RequiredSeconds { get; set; }

    /// <summary>Share of the page content that has been on screen, 0..1.</summary>
    [Range(0, 1)]
    public double Coverage { get; set; }

    [System.Text.Json.Serialization.JsonIgnore]
    public int UserId { get; set; }
}

public class PageProgressDTO
{
    public int PageIndex { get; set; }

    public int ActiveSeconds { get; set; }

    public bool Completed { get; set; }
}

public class PagePingResultDTO
{
    public int CourseUnitId { get; set; }

    public int PageIndex { get; set; }

    public bool Completed { get; set; }

    public int ActiveSeconds { get; set; }

    /// <summary>Completed pages of the unit after this ping (= unit degree for lessons).</summary>
    public int Degree { get; set; }
}

public class ProgressSummaryDTO
{
    public ProgressCounterDTO Courses { get; set; } = new();

    public ProgressCounterDTO Lessons { get; set; } = new();

    public ProgressCounterDTO Exercises { get; set; } = new();

    public ProgressCounterDTO Tests { get; set; } = new();

    public int PagesRead { get; set; }

    public int PagesTotal { get; set; }
}

public class ProgressCounterDTO
{
    public int Done { get; set; }

    public int Total { get; set; }
}
