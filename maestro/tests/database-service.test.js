const { parseCsv, parseJson, buildMetadataSummary, inferRoutingRecommendation } = require('../database-service');
const { buildGeminiPrompt, parseGeminiRecommendation } = require('../gemini-service');

describe('database service helpers', () => {
  test('parseCsv converts CSV content into row objects', () => {
    const rows = parseCsv('name,age\nAda,36\nGrace,45');

    expect(rows).toEqual([
      { name: 'Ada', age: '36' },
      { name: 'Grace', age: '45' },
    ]);
  });

  test('parseJson returns an array for object and array payloads', () => {
    expect(parseJson('{"name":"Ada"}')).toEqual([{ name: 'Ada' }]);
    expect(parseJson('[{"name":"Ada"},{"name":"Grace"}]')).toEqual([
      { name: 'Ada' },
      { name: 'Grace' },
    ]);
  });

  test('buildMetadataSummary aggregates operation counts', () => {
    const summary = buildMetadataSummary({
      databases: [
        { status: 'created' },
        { status: 'error' },
      ],
      imports: [
        { status: 'imported' },
        { status: 'local' },
        { status: 'error' },
      ],
    });

    expect(summary.totalDatabases).toBe(2);
    expect(summary.totalImports).toBe(3);
    expect(summary.createdDatabases).toBe(1);
    expect(summary.failedOperations).toBe(1);
    expect(summary.lastUpdated).toBeDefined();
  });

  test('inferRoutingRecommendation detects search-heavy content', () => {
    const recommendation = inferRoutingRecommendation({
      rows: [{ title: 'Sample article', content: 'hello world' }],
      originalName: 'articles.csv',
    });

    expect(recommendation.target).toBe('elasticsearch');
    expect(recommendation.reason).toContain('search');
  });

  test('buildGeminiPrompt creates a compact context for the model', () => {
    const prompt = buildGeminiPrompt({
      rows: [{ title: 'Example', content: 'hello' }],
      originalName: 'articles.csv',
      metadata: { totalImports: 2 },
    });

    expect(prompt).toContain('MAESTRO');
    expect(prompt).toContain('articles.csv');
    expect(prompt).toContain('title');
  });

  test('parseGeminiRecommendation converts a JSON response into a normalized recommendation', () => {
    const parsed = parseGeminiRecommendation('{"target":"postgres","confidence":"high","reason":"structured data","suggestedCollection":"orders"}');

    expect(parsed.target).toBe('postgres');
    expect(parsed.confidence).toBe('high');
    expect(parsed.suggestedCollection).toBe('orders');
  });
});
