using R7L.Models;

namespace R7L.DTO.Comment;

public class CommentReadDTO
{
    public int Id { get; set; }

    public string AuthorFirstName { get; set; } = "";

    public string AuthorLastName { get; set; } = "";

    public string Content { get; set; } = "";

    // Always serialized as UTC ("...Z"): the column is `timestamp without time zone` and the service writes UTC.
    public DateTime PublicationDateTime { get; set; }

    public int? RepliesCount { get; set; }

    public CommentReadDTO() { }

    public CommentReadDTO(UserCourseUnitComment comment, int? repliesCount = null)
    {
        Id = comment.Id;
        AuthorFirstName = comment.User.FirstName;
        AuthorLastName = comment.User.LastName;
        Content = comment.Content;
        PublicationDateTime = DateTime.SpecifyKind(comment.PublicationDateTime, DateTimeKind.Utc);
        RepliesCount = repliesCount;
    }
}
