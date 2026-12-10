using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Microsoft.AspNetCore.StaticFiles;
using R7L.Services.Resource;
using R7L.DTO.Resource;

[ApiController]
[Route("api/resource")]
public class ResourceController : ControllerBase
{
    private const string ResourceRoot = "/resources";
    private static readonly FileExtensionContentTypeProvider MimeTypes = new();
    private static readonly HashSet<string> PublicImageExtensions =
        new(StringComparer.OrdinalIgnoreCase) { ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp" };
    // expected solutions, test keys and uploads: admin only
    private static readonly HashSet<string> RestrictedRoots =
        new(StringComparer.OrdinalIgnoreCase) { "Tests", "exercises", "temp_exercise", "temp_exercise_desc" };

    private readonly string _resourceRoot = ResourceRoot;
    private readonly ResourceProcessingService _resourceProcessingService;
    private readonly IConfiguration _config;

    public ResourceController(ResourceProcessingService resourceProcessingService, IConfiguration config)
    {
        _resourceProcessingService = resourceProcessingService;
        _config = config;
    }

    /// <summary>Maps a request path onto the resource root; null when it would leave it (.., rooted, NUL).</summary>
    private string? ResolveSafe(string? relative)
    {
        relative ??= "";
        if (relative.Contains('\0') || Path.IsPathRooted(relative))
            return null;
        if (relative.Split('/', '\\').Any(seg => seg == ".."))
            return null;

        var root = Path.GetFullPath(_resourceRoot);
        var full = Path.GetFullPath(Path.Combine(root, relative));
        var rootWithSep = root.EndsWith(Path.DirectorySeparatorChar) ? root : root + Path.DirectorySeparatorChar;
        return full == root || full.StartsWith(rootWithSep, StringComparison.Ordinal) ? full : null;
    }

    private static string ContentTypeOf(string filePath)
    {
        if (filePath.EndsWith(".md", StringComparison.OrdinalIgnoreCase))
            return "text/markdown; charset=utf-8";
        return MimeTypes.TryGetContentType(filePath, out var ct) ? ct : "application/octet-stream";
    }

    private bool IsRestricted(string relative)
    {
        var first = relative.Split('/', '\\', StringSplitOptions.RemoveEmptyEntries).FirstOrDefault();
        return first != null && RestrictedRoots.Contains(first);
    }

    /// <summary>
    /// Old conversions wrote image links without the numeric page prefix (imgs/Name/image1.png) while the folder is
    /// imgs/1-Name/. Resolve such a request to the single matching "N-Name" folder.
    /// </summary>
    private string? FindImageWithPrefixFallback(string filePath)
    {
        var dir = Path.GetDirectoryName(filePath);
        var file = Path.GetFileName(filePath);
        var imgsDir = dir == null ? null : Path.GetDirectoryName(dir);
        if (dir == null || imgsDir == null || !Directory.Exists(imgsDir))
            return null;
        var name = Path.GetFileName(dir);
        var candidates = Directory.EnumerateDirectories(imgsDir)
            .Where(d => Path.GetFileName(d).EndsWith("-" + name, StringComparison.OrdinalIgnoreCase))
            .Select(d => Path.Combine(d, file))
            .Where(System.IO.File.Exists)
            .ToList();
        return candidates.Count == 1 ? candidates[0] : null;
    }

    [HttpGet("public/{*path}")]
    [AllowAnonymous]
    public IActionResult GetPublicImage(string path)
    {
        var filePath = ResolveSafe(path);
        if (filePath == null || !PublicImageExtensions.Contains(Path.GetExtension(filePath)))
            return NotFound();
        if (IsRestricted(path))
            return NotFound();

        if (!System.IO.File.Exists(filePath))
        {
            filePath = FindImageWithPrefixFallback(filePath);
            if (filePath == null)
                return NotFound();
        }

        Response.Headers.CacheControl = "public, max-age=3600";
        var contentType = ContentTypeOf(filePath);
        // SVG may carry scripts: never let it run in our origin
        if (contentType == "image/svg+xml")
            Response.Headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox";
        Response.Headers["X-Content-Type-Options"] = "nosniff";
        return PhysicalFile(filePath, contentType);
    }

    [Authorize]
    [HttpGet("list/{*path}")]
    public IActionResult ListFiles(string path)
    {
        var dirPath = ResolveSafe(path);
        if (dirPath == null || !Directory.Exists(dirPath))
            return NotFound(new { message = "Каталог не найден" });
        if (IsRestricted(path ?? "") && !User.IsInRole("admin"))
            return Forbid();

        var files = Directory.GetFiles(dirPath)
            .Select(f => Path.GetFileName(f))
            .ToArray();
        return Ok(files);
    }

    [HttpGet("internal/{*path}")]
    public IActionResult GetInternalResource(string path)
    {
        var remoteIp = HttpContext.Connection.RemoteIpAddress;
        if (remoteIp == null || !remoteIp.ToString().StartsWith("172."))
            return Unauthorized();

        var filePath = ResolveSafe(path);
        if (filePath == null || !System.IO.File.Exists(filePath))
            return NotFound();

        return PhysicalFile(filePath, "application/octet-stream", Path.GetFileName(filePath));
    }

    [Authorize]
    [HttpGet("{*path}")]
    public IActionResult GetResource(string path)
    {
        var filePath = ResolveSafe(path);
        if (filePath == null || !System.IO.File.Exists(filePath))
            return NotFound(new { message = "Файл не найден" });
        if (IsRestricted(path) && !User.IsInRole("admin"))
            return Forbid();

        Response.Headers["X-Content-Type-Options"] = "nosniff";
        var contentType = ContentTypeOf(filePath);
        if (contentType is "image/svg+xml" or "text/html")
            contentType = "application/octet-stream";
        return PhysicalFile(filePath, contentType);
    }

    [Authorize(Roles = "admin")]
    [HttpPost("upload")]
    [Consumes("multipart/form-data")]
    public async Task<IActionResult> UploadResource([FromForm] UploadResourceRequest request)
    {
        var file = request.File;
        var subdir = request.Subdir;
        var courseId = request.CourseId;
        var orderInCourse = request.OrderInCourse;
        var name = request.Name;

        if (file == null || file.Length == 0)
            return BadRequest(new { message = "Файл не выбран" });
        if (ResolveSafe(subdir) == null)
            return BadRequest(new { message = "Некорректный каталог" });
        // the name becomes a file/folder name: no separators
        if (!string.IsNullOrEmpty(name))
            name = name.Replace('/', '_').Replace('\\', '_').Replace("..", "_");

        string fileName = !string.IsNullOrWhiteSpace(name)
            ? name + Path.GetExtension(file.FileName)
            : Path.GetFileName(file.FileName);

        string savePath;
        string returnPath;

        if ((subdir ?? "").ToLower() == "exercise_desc")
        {
            var tempDir = Path.Combine(_resourceRoot, "temp_exercise_desc");
            Directory.CreateDirectory(tempDir);
            fileName = name + "_temp" + Path.GetExtension(file.FileName);
            savePath = Path.Combine(tempDir, fileName);
            returnPath = $"temp_exercise_desc/{fileName}";
        }
        else
        {
            var saveDir = Path.Combine(_resourceRoot, subdir ?? "");
            Directory.CreateDirectory(saveDir);
            savePath = Path.Combine(saveDir, fileName);
            returnPath = $"{subdir}/{fileName}";
        }

        using (var stream = new FileStream(savePath, FileMode.Create))
        {
            await file.CopyToAsync(stream);
        }

        var ok = await _resourceProcessingService.ProcessResourceAsync(subdir, savePath, courseId, orderInCourse, name);
        if (!ok)
            return StatusCode(500, new { message = "Ошибка обработки ресурса микросервисом" });

        return Ok(new { path = returnPath });
    }
    [Authorize(Roles = "student,admin")]
    [HttpPost("upload/temp_exercise")]
    [Consumes("multipart/form-data")]
    public async Task<IActionResult> UploadTempExercise([FromForm] UploadTempExerciseRequest request)
    {
        var file = request.File;
        var userId = request.UserId;

        if (file == null || file.Length == 0)
            return BadRequest(new { message = "Файл не выбран" });

        // the owner comes from the token, not from the form
        userId = User.FindFirst(System.IdentityModel.Tokens.Jwt.JwtRegisteredClaimNames.Sub)?.Value
            ?? User.FindFirst(System.Security.Claims.ClaimTypes.NameIdentifier)?.Value
            ?? "unknown";

        var saveDir = Path.Combine(_resourceRoot, "temp_exercise");
        Directory.CreateDirectory(saveDir);
        var ext = Path.GetExtension(file.FileName);
        var fileName = $"user_{userId}_{DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()}{ext}";
        var savePath = Path.Combine(saveDir, fileName);

        using (var stream = new FileStream(savePath, FileMode.Create))
        {
                await file.CopyToAsync(stream);
        }

        return Ok(new { path = $"temp_exercise/{fileName}" });
    }


}
