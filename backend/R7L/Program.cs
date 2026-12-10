using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.EntityFrameworkCore;
using Microsoft.IdentityModel.Tokens;
using Microsoft.AspNetCore.Mvc;
using R7L;
using R7L.Services.Comment;
using R7L.Services.Course;
using R7L.Services.CourseProgress;
using R7L.Services.CourseUnit;
using R7L.Services.Resource;
using R7L.Services.Test;
using R7L.Services.User;
using System.Security.Claims;
using System.Text;


var builder = WebApplication.CreateBuilder(args);
builder.Services.AddHttpClient<ResourceProcessingService>();
builder.Services.AddScoped<ResourceProcessingService>();

builder.Services.AddDbContext<AppDbContext>(options =>
    options.UseLazyLoadingProxies().UseNpgsql(builder.Configuration.GetConnectionString("DefaultConnection")));

builder.Services.AddScoped<IUserService, UserService>();
builder.Services.AddScoped<ICommentService, CommentService>();
builder.Services.AddScoped<ICourseService, CourseService>();
builder.Services.AddScoped<ICourseUnitService, CourseUnitService>();
builder.Services.AddScoped<ICourseProgressService, CourseProgressService>();
builder.Services.AddScoped<ITestService, TestService>();

var jwtSecret = builder.Configuration["JWT_SECRET"];
builder.Services.AddAuthentication(options =>
{
    options.DefaultAuthenticateScheme = JwtBearerDefaults.AuthenticationScheme;
    options.DefaultChallengeScheme = JwtBearerDefaults.AuthenticationScheme;
})
.AddJwtBearer(options =>
{
    options.TokenValidationParameters = new TokenValidationParameters
    {
        ValidateIssuer = false,
        ValidateAudience = false,
        ValidateLifetime = true,
        ValidateIssuerSigningKey = true,
        IssuerSigningKey = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(jwtSecret)),
        ClockSkew = TimeSpan.FromMinutes(2),
        RoleClaimType = ClaimTypes.Role
    };
});

builder.Services.AddAuthorization();
builder.Services.AddControllers()
    .ConfigureApiBehaviorOptions(o =>
    {
        // one error shape for the whole API: { message, errors?: { field: [text] } }
        o.InvalidModelStateResponseFactory = ctx =>
        {
            var errors = ctx.ModelState
                .Where(e => e.Value is { Errors.Count: > 0 })
                .ToDictionary(
                    e => e.Key,
                    e => e.Value!.Errors
                        .Select(x => string.IsNullOrWhiteSpace(x.ErrorMessage) ? "Некорректное значение" : x.ErrorMessage)
                        .ToArray());
            var first = errors.Values.SelectMany(v => v).FirstOrDefault() ?? "Некорректные данные";
            return new BadRequestObjectResult(new { message = first, errors });
        };
    });


var app = builder.Build();

// Uniform JSON errors instead of an empty 500 / stack trace.
app.Use(async (context, next) =>
{
    try
    {
        await next();
    }
    catch (Exception ex) when (!context.Response.HasStarted)
    {
        var logger = context.RequestServices.GetRequiredService<ILogger<Program>>();
        var (status, message) = ex switch
        {
            KeyNotFoundException => (StatusCodes.Status404NotFound, "Запрошенный объект не найден"),
            System.Data.DuplicateNameException => (StatusCodes.Status409Conflict, "Такое значение уже существует"),
            ArgumentException => (StatusCodes.Status400BadRequest, ex.Message),
            _ => (StatusCodes.Status500InternalServerError, "Внутренняя ошибка сервера")
        };
        if (status >= 500)
            logger.LogError(ex, "Unhandled exception: {Method} {Path} (trace {TraceId})", context.Request.Method, context.Request.Path, context.TraceIdentifier);
        else
            logger.LogInformation("{Status} {Method} {Path}: {Error}", status, context.Request.Method, context.Request.Path, ex.Message);

        context.Response.Clear();
        context.Response.StatusCode = status;
        await context.Response.WriteAsJsonAsync(new { message, traceId = context.TraceIdentifier });
    }
});


app.UseAuthentication();
app.UseAuthorization();

app.MapControllers();

app.Run();