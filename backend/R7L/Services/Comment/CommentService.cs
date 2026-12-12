using Microsoft.EntityFrameworkCore;
using R7L.DTO.Comment;
using R7L.Models;

namespace R7L.Services.Comment;

public class CommentService : ICommentService
{
    private readonly AppDbContext _context;


    public CommentService(AppDbContext context)
    {
        _context = context;
    }


    public async Task<UserCourseUnitComment> GetCommentById(int commentId)
    {
        UserCourseUnitComment? comment = await _context.UserCourseUnitComments
            .Where(c => c.Id == commentId)
            .FirstOrDefaultAsync();

        if (comment is null)
            throw Errors.Errors.KeyNotFound("user course unit comment", "id", commentId);

        return comment;
    }

    public async Task<UserCourseUnitComment> CreateComment(int authorId, CommentCreateDTO createDTO)
    {
        var content = (createDTO.Content ?? "").Trim();
        if (content.Length == 0)
            throw new ArgumentException("Комментарий не может быть пустым");
        if (content.Length > 255)
            throw new ArgumentException("Комментарий не должен быть длиннее 255 символов");

        if (!await _context.CourseUnits.AnyAsync(u => u.Id == createDTO.CourseUnitId))
            throw Errors.Errors.KeyNotFound("course unit", "id", createDTO.CourseUnitId);

        if (createDTO.ReplyToCommentId is int replyId
            && !await _context.UserCourseUnitComments.AnyAsync(c => c.Id == replyId && c.CourseUnitId == createDTO.CourseUnitId && !c.IsDeleted))
            throw Errors.Errors.KeyNotFound("comment", "id", replyId);

        var newComment = _context.CreateProxy<UserCourseUnitComment>();

        newComment.CourseUnitId = createDTO.CourseUnitId;
        newComment.UserId = authorId;
        newComment.Content = content;
        newComment.ReplyTo = createDTO.ReplyToCommentId;

        newComment.PublicationDateTime = DateTime.SpecifyKind(DateTime.UtcNow, DateTimeKind.Unspecified);

        await _context.UserCourseUnitComments.AddAsync(newComment);
        await _context.SaveChangesAsync();

        // the navigation is needed for CommentReadDTO (lazy-loading proxies load it on first access)
        return newComment;
    }

    public async Task<List<CommentReadDTO>> GetComments(int courseUnitId,
        int? replyTo, bool sortAscending, int since, int count)
    {
        since = Math.Max(since, 1);
        count = Math.Clamp(count, 1, 200);

        var comments = _context.UserCourseUnitComments
            .AsNoTracking()
            .Where(c => c.CourseUnitId == courseUnitId && c.ReplyTo == replyTo && !c.IsDeleted);

        var sortedComments = sortAscending
            ? comments.OrderBy(c => c.PublicationDateTime).ThenBy(c => c.Id)
            : comments.OrderByDescending(c => c.PublicationDateTime).ThenByDescending(c => c.Id);

        // plain scalar projection: no constructor with entity arguments inside the query
        var rows = await sortedComments
            .Skip(since - 1)
            .Take(count)
            .Select(c => new
            {
                c.Id,
                c.User.FirstName,
                c.User.LastName,
                c.Content,
                c.PublicationDateTime,
                RepliesCount = c.InverseReplyToNavigation.Count(r => !r.IsDeleted)
            })
            .ToListAsync();

        return rows.Select(r => new CommentReadDTO
        {
            Id = r.Id,
            AuthorFirstName = r.FirstName,
            AuthorLastName = r.LastName,
            Content = r.Content,
            PublicationDateTime = DateTime.SpecifyKind(r.PublicationDateTime, DateTimeKind.Utc),
            RepliesCount = r.RepliesCount
        }).ToList();
    }

    public async Task DeleteComment(int commentId)
    {
        UserCourseUnitComment comment = await GetCommentById(commentId);
        comment.IsDeleted = true;
        await _context.SaveChangesAsync();
    }
}
