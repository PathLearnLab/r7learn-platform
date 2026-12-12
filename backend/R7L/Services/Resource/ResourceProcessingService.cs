using System.Text.Json;
namespace R7L.Services.Resource
{
    public class ResourceProcessingService
    {
        private readonly HttpClient _httpClient;
        private readonly ILogger<ResourceProcessingService> _logger;
        private readonly IConfiguration _config;

        public ResourceProcessingService(HttpClient httpClient, ILogger<ResourceProcessingService> logger, IConfiguration config)
        {
            _httpClient = httpClient;
            _logger = logger;
            _config = config;
        }

        private static int? ExtractUnitId(string response)
        {
            try
            {
                using var json = JsonDocument.Parse(response);
                if (json.RootElement.ValueKind == JsonValueKind.Number && json.RootElement.TryGetInt32(out var id))
                    return id;
                if (json.RootElement.ValueKind == JsonValueKind.Object && json.RootElement.TryGetProperty("id", out var idElement) && idElement.TryGetInt32(out id))
                    return id;
            }
            catch (JsonException) { }
            return null;
        }

        public async Task<ResourceProcessingResult> ProcessResourceAsync(string subdir, string filePath, int? courseId = null, int? orderInCourse = null, string name = null, int? unitId = null)
        {
            try
            {
                _logger.LogInformation($"ProcessResourceAsync: subdir={subdir}, filePath={filePath}, courseId={courseId}, orderInCourse={orderInCourse}, name={name}");

                int validCourseId = (courseId.HasValue && courseId.Value > 0) ? courseId.Value : 1;
                int validOrderInCourse = (orderInCourse.HasValue && orderInCourse.Value > 0) ? orderInCourse.Value : 1;

                if (string.IsNullOrWhiteSpace(filePath) || !System.IO.File.Exists(filePath))
                {
                    _logger.LogError($"File not found or path is empty: {filePath}");
                    return new ResourceProcessingResult { Success = false };
                }

                switch (subdir)
                {
                    case "docx":
                        {
                            // Converter: convertDocx
                            var url = _config["Services:ConverterUrl"] + "/convertDocx";
                            using var form = new MultipartFormDataContent();
                            form.Add(new StreamContent(System.IO.File.OpenRead(filePath)), "docx", System.IO.Path.GetFileName(filePath));
                            form.Add(new StringContent(validCourseId.ToString()), "courseId");
                            form.Add(new StringContent(validOrderInCourse.ToString()), "orderInCourse");
                            string validName = !string.IsNullOrWhiteSpace(name) ? name : System.IO.Path.GetFileNameWithoutExtension(filePath);
                            form.Add(new StringContent(validName), "name");
                            _logger.LogInformation($"POST {url} file={filePath} courseId={validCourseId} orderInCourse={validOrderInCourse} name={validName}");
                            var resp = await _httpClient.PostAsync(url, form);
                            var respContent = await resp.Content.ReadAsStringAsync();
                            _logger.LogInformation($"Response: {resp.StatusCode} {respContent}");
                            return new ResourceProcessingResult { Success = resp.IsSuccessStatusCode, UnitId = resp.IsSuccessStatusCode ? ExtractUnitId(respContent) : null };
                        }
                    case "unit":
                    case "lesson":
                    case "exercise":
                        {
                            // Converter: CreateLesson or CreateExercise
                            string validName = !string.IsNullOrWhiteSpace(name) ? name : System.IO.Path.GetFileNameWithoutExtension(filePath);
                            if (string.IsNullOrWhiteSpace(validName))
                            {
                                _logger.LogError($"Parameter 'name' is required for {subdir} and could not be determined.");
                                return new ResourceProcessingResult { Success = false };
                            }
                            var url = _config["Services:ConverterUrl"] + "/CreateLesson";
                            if (subdir == "exercise")
                                url = _config["Services:ConverterUrl"] + "/CreateExercise";
                            using var form = new MultipartFormDataContent();
                            form.Add(new StreamContent(System.IO.File.OpenRead(filePath)), "docx", System.IO.Path.GetFileName(filePath));
                            form.Add(new StringContent(validName), "name");
                            form.Add(new StringContent(validCourseId.ToString()), "courseId");
                            form.Add(new StringContent(validOrderInCourse.ToString()), "orderInCourse");
                            _logger.LogInformation($"POST {url} file={filePath} name={validName} courseId={validCourseId} orderInCourse={validOrderInCourse}");
                            var resp = await _httpClient.PostAsync(url, form);
                            var respContent = await resp.Content.ReadAsStringAsync();
                            _logger.LogInformation($"Response: {resp.StatusCode} {respContent}");
                            return new ResourceProcessingResult { Success = resp.IsSuccessStatusCode, UnitId = resp.IsSuccessStatusCode ? ExtractUnitId(respContent) : null };
                        }
                    case "Tests":
                        {
                            // TestCreator: CreateNewTest
                            var url = _config["Services:TestCreatorUrl"] + "/CreateNewTest";
                            string validName = !string.IsNullOrWhiteSpace(name) ? name : System.IO.Path.GetFileNameWithoutExtension(filePath);
                            var body = new
                            {
                                courseId = validCourseId,
                                orderInCourse = validOrderInCourse,
                                testInfoPath = filePath,
                                name = validName
                            };
                            _logger.LogInformation($"POST {url} body={{courseId={validCourseId}, orderInCourse={validOrderInCourse}, testInfoPath={filePath}, name={validName}}}");
                            var resp = await _httpClient.PostAsJsonAsync(url, body);
                            var respContent = await resp.Content.ReadAsStringAsync();
                            _logger.LogInformation($"Response: {resp.StatusCode} {respContent}");
                            return new ResourceProcessingResult { Success = resp.IsSuccessStatusCode, UnitId = resp.IsSuccessStatusCode ? ExtractUnitId(respContent) : null };
                        }
                    case "exercise_desc":
                        {
                            // Converter: CreateExerciseInfo
                            string validName = !string.IsNullOrWhiteSpace(name) ? name : System.IO.Path.GetFileNameWithoutExtension(filePath);
                            if (string.IsNullOrWhiteSpace(validName))
                            {
                                _logger.LogError("Parameter 'name' is required for exercise_desc and could not be determined.");
                                return new ResourceProcessingResult { Success = false };
                            }
                            if (!unitId.HasValue || unitId.Value <= 0)
                            {
                                _logger.LogError("Valid unitId is required for exercise_desc.");
                                return new ResourceProcessingResult { Success = false };
                            }
                            var url = _config["Services:ConverterUrl"] + "/CreateExerciseInfo";
                            using var form = new MultipartFormDataContent();
                            form.Add(new StreamContent(System.IO.File.OpenRead(filePath)), "descDocx", "description.docx");
                            form.Add(new StringContent(validName), "name");
                            form.Add(new StringContent(unitId.Value.ToString()), "unitId");
                            _logger.LogInformation($"POST {url} file={filePath} name={validName} unitId={unitId}");
                            var resp = await _httpClient.PostAsync(url, form);
                            var respContent = await resp.Content.ReadAsStringAsync();
                            _logger.LogInformation($"Response: {resp.StatusCode} {respContent}");
                            return new ResourceProcessingResult { Success = resp.IsSuccessStatusCode, UnitId = resp.IsSuccessStatusCode ? unitId : null };
                        }
                    case "exercises":
                        {
                            // ExerciseCheck: CreateNewExercise
                            string validName = !string.IsNullOrWhiteSpace(name) ? name : System.IO.Path.GetFileNameWithoutExtension(filePath);
                            if (string.IsNullOrWhiteSpace(validName))
                            {
                                _logger.LogError("Parameter 'name' is required for exercises and could not be determined.");
                                return new ResourceProcessingResult { Success = false };
                            }
                            var url = _config["Services:ExerciseCheckUrl"] + "/CreateNewExercise";
                            var body = new
                            {
                                courseId = validCourseId,
                                orderInCourse = validOrderInCourse,
                                name = validName,
                                expectedSolutionPath = filePath
                            };
                            _logger.LogInformation($"POST {url} body={{courseId={validCourseId}, orderInCourse={validOrderInCourse}, name={validName}, expectedSolutionPath={filePath}}}");
                            var resp = await _httpClient.PostAsJsonAsync(url, body);
                            var respContent = await resp.Content.ReadAsStringAsync();
                            _logger.LogInformation($"Response: {resp.StatusCode} {respContent}");
                            return new ResourceProcessingResult { Success = resp.IsSuccessStatusCode, UnitId = resp.IsSuccessStatusCode ? ExtractUnitId(respContent) : null };
                        }
                    default:
                        _logger.LogWarning($"Unknown resource subdir: {subdir}");
                        return new ResourceProcessingResult { Success = false };
                }
            }
            catch (System.Exception ex)
            {
                _logger.LogError(ex, $"Ошибка при обработке ресурса: {ex.Message}");
                return new ResourceProcessingResult { Success = false };
            }
        }
    }
}
