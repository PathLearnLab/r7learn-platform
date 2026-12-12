namespace R7L.Models;

/// <summary>Per-page reading state of a lesson for one user (server-validated).</summary>
public partial class UserCourseUnitPage
{
    public int Id { get; set; }

    public int UserId { get; set; }

    public int CourseUnitId { get; set; }

    public int PageIndex { get; set; }

    public int ActiveSeconds { get; set; }

    public bool Completed { get; set; }

    public DateTime FirstOpenedAt { get; set; }

    public DateTime LastPingAt { get; set; }

    public DateTime? CompletedAt { get; set; }

    public virtual CourseUnit CourseUnit { get; set; } = null!;

    public virtual User User { get; set; } = null!;
}
