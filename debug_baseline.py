from src.evolution.baseline import BaselineComparator

comparator = BaselineComparator()
comparator.register_baseline('base_1', {
    'correctness': [0.7, 0.75, 0.8, 0.72, 0.78],
    'autonomy': [0.6, 0.65, 0.7, 0.62, 0.68],
})
candidate_metrics = {
    'correctness': [0.8, 0.85, 0.9, 0.82, 0.88],
    'autonomy': [0.7, 0.75, 0.8, 0.72, 0.78],
}
print('Baseline data keys:', list(comparator.baselines['base_1'].keys()))
print('Candidate metrics keys:', list(candidate_metrics.keys()))
print('Config metrics_to_compare:', comparator.config.metrics_to_compare)
for metric_name in comparator.config.metrics_to_compare:
    in_baseline = metric_name in comparator.baselines['base_1']
    in_candidate = metric_name in candidate_metrics
    print(f'Metric: {metric_name}, in baseline: {in_baseline}, in candidate: {in_candidate}')
    if metric_name in comparator.baselines['base_1'] and metric_name in candidate_metrics:
        baseline_values = comparator.baselines['base_1'][metric_name]
        candidate_values = candidate_metrics[metric_name]
        print(f'  Baseline values: {baseline_values}')
        print(f'  Candidate values: {candidate_values}')
        print(f'  Baseline len: {len(baseline_values)}, Candidate len: {len(candidate_values)}')
        print(f'  Min sample size: {comparator.config.minimum_sample_size}')

results = comparator.compare_with_baseline('base_1', candidate_metrics, 'candidate_1')
print('Results:', len(results))
for r in results:
    print(r.metric_name, r.baseline_value, r.candidate_value, r.absolute_difference)