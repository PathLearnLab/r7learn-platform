using System.ComponentModel.DataAnnotations;

namespace R7L.DTO.Comment;

public class CommentCreateDTO
{
    [Required(ErrorMessage = "Не указан раздел курса")]
    public int CourseUnitId { get; set; }

    // Ignored: the author is always taken from the JWT. Kept so older clients that still send it do not break.
    public int? AuthorId { get; set; }

    [Required(ErrorMessage = "Комментарий не может быть пустым")]
    [MaxLength(255, ErrorMessage = "Комментарий не должен быть длиннее 255 символов")]
    public string Content { get; set; } = "";

    public int? ReplyToCommentId { get; set; }
}
