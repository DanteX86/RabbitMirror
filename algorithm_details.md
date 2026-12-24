# RabbitMirror Algorithm Details

## Overview

This document provides detailed technical documentation of all analysis algorithms implemented in RabbitMirror. Each algorithm is documented with its mathematical foundations, parameter tuning guidelines, and implementation details.

## Table of Contents

- [Activity Count Logic](#activity-count-logic)
- [Content Clustering Methods](#content-clustering-methods)
- [Activity Change Logic](#activity-change-logic)
- [Profile Simulation Approaches](#profile-simulation-approaches)
- [Temporal Analysis Techniques](#temporal-analysis-techniques)
- [Algorithm Parameters Reference](#algorithm-parameters-reference)
- [Performance Considerations](#performance-considerations)

---

## Activity Count Logic

**Module**: `activity_counts.py`
**Class**: `ActivityCounts`

Counts features of recorded viewing. Counts are not combined into a score.

- **Same video**: `video_id` matches, or the exact title when a record has no `video_id`
- **`repeat_views`**: records minus unique videos, excluding records with neither field
- **`back_to_back_repeats`**: consecutive records of the same video
- **`rapid_starts`**: gaps shorter than `rapid_minutes` (default: 5)
- **`sessions`**: split where a gap is longer than `session_gap_minutes` (default: 30)

Ordinary habits such as replaying music, watching short videos or following a series can produce any of these counts. They do not show automation or manipulation.

---

## Content Clustering Methods

### DBSCAN Clustering Algorithm

**Module**: `cluster_engine.py`
**Class**: `ClusterEngine`

#### Algorithm Description
Groups similar videos using Density-Based Spatial Clustering of Applications with Noise (DBSCAN).

#### Mathematical Foundation
```
Core Point: |N(p)| >= min_samples
Border Point: |N(p)| < min_samples but in neighborhood of core point
Noise Point: Neither core nor border point
Cluster Formation: Connected components of core and border points
```

#### Parameters
- **`eps`**: Maximum distance between samples (default: 0.3)
- **`min_samples`**: Minimum samples for dense region (default: 5)

#### Implementation Pipeline
1. **Text Vectorization**: TF-IDF transformation of video titles
2. **Feature Matrix**: Create numerical representation of content
3. **Distance Calculation**: Euclidean distance in TF-IDF space
4. **Cluster Formation**: Apply DBSCAN algorithm
5. **Result Processing**: Group videos by cluster labels

#### Advantages
- **No cluster count assumption**: Automatically determines cluster count
- **Noise handling**: Identifies outlier videos as noise
- **Arbitrary shapes**: Can find non-spherical clusters

#### Parameter Tuning Guidelines
- **Low eps (0.1-0.2)**: Smaller, more specific clusters
- **High eps (0.5-0.8)**: Larger, more general clusters
- **Low min_samples (2-3)**: More clusters, sensitive to small groups
- **High min_samples (10+)**: Fewer clusters, requires strong patterns

---

## Activity Change Logic

**Module**: `activity_change.py`
**Method**: `ActivityChange.compare()`

Compares two adjacent windows of `period_days` each. The recent window ends at the last record, so it always contains at least one.

```
Record count change: recent_records / previous_records - 1
Channel share change: recent_share[channel] - previous_share[channel]
```

Shares use only records that name a channel; the rest are counted separately. Changes are `null` when the history does not cover both windows or the previous window is empty.

A watch history does not record what was recommended or withheld, so these values cannot show suppression.

---

## Profile Simulation Approaches

### Statistical Pattern Extraction

**Module**: `profile_simulator.py`
**Class**: `ProfileSimulator`

#### Algorithm Description
Extracts statistical patterns from existing profiles to generate synthetic viewing histories.

#### Pattern Extraction Methods

##### Time Distribution Analysis
```python
def _analyze_time_distribution(profile):
    hours = [datetime.fromisoformat(entry["timestamp"]).hour for entry in profile]
    hist, _ = np.histogram(hours, bins=24, range=(0, 24))
    return hist / hist.sum()  # Normalize to probabilities
```

##### Content Distribution Analysis
```python
def _analyze_content_distribution(profile):
    categories = classify_content(profile)  # Rule-based classification
    total = len(profile)
    return {category: count/total for category, count in categories.items()}
```

##### Interval Distribution Analysis
```python
def _analyze_interval_distribution(profile):
    intervals = []
    for i in range(1, len(profile)):
        interval = (current_time - previous_time).total_seconds() / 60
        if interval < 24 * 60:  # Filter out day-long gaps
            intervals.append(interval)
    hist, _ = np.histogram(intervals, bins=50)
    return hist / hist.sum()
```

#### Simulation Generation Process
1. **Pattern Learning**: Extract statistical distributions from base profile
2. **Timeline Generation**: Create temporal framework for simulation
3. **Content Generation**: Sample content types based on learned distributions
4. **Temporal Placement**: Place videos according to time patterns
5. **Title Generation**: Create realistic titles using pattern templates

#### Title Pattern Templates
```python
title_patterns = {
    "CREATOR - CONTENT": "Creator{id} - Content{id}",
    "SERIES_WITH_EPISODE": "Series{id} EP.{episode}",
    "TITLE_WITH_PARENTHESES": "Title{id} (Detail{id})",
    "TITLE_WITH_BRACKETS": "Title{id} [Info{id}]",
    "SIMPLE_TITLE": "Simple Title {id}"
}
```

---

## Temporal Analysis Techniques

### Trend Detection Algorithm

**Module**: `trend_analyzer.py`
**Class**: `TrendAnalyzer`

#### Algorithm Description
Analyzes temporal trends using statistical methods including linear regression and correlation analysis.

#### Mathematical Foundation
```
Linear Regression: y = mx + b
Slope Calculation: m = Σ((x - x̄)(y - ȳ)) / Σ((x - x̄)²)
Correlation: r = Σ((x - x̄)(y - ȳ)) / √(Σ(x - x̄)² × Σ(y - ȳ)²)
Trend Strength: |r|
Trend Direction: sign(m)
```

#### Metrics Analyzed
- **Video Count**: Number of videos watched per period
- **Total Duration**: Total watch time per period
- **Average Duration**: Mean video length per period
- **Unique Channels**: Channel diversity per period
- **Categories Diversity**: Content category variety
- **Viewing Velocity**: Videos per hour of content
- **Session Count**: Number of viewing sessions

#### Time Periods Supported
- **Daily**: Day-by-day analysis
- **Weekly**: Week-by-week analysis (Monday-based weeks)
- **Monthly**: Month-by-month analysis

#### Trend Classification
```python
def classify_trend(slope, std_threshold):
    if abs(slope) < std_threshold:
        return "stable"
    elif slope > 0:
        return "increasing"
    else:
        return "decreasing"
```

### Significant Change Detection

**Module**: `trend_analyzer.py`
**Method**: `_detect_significant_changes()`

#### Algorithm Description
Identifies sudden, significant changes in viewing patterns using percentage change thresholds.

#### Change Detection Logic
```python
def detect_significant_change(current_value, previous_value, threshold=50.0):
    if previous_value != 0:
        change_percentage = ((current_value - previous_value) / previous_value) * 100
        return abs(change_percentage) > threshold
    return False
```

#### Significance Thresholds
- **Major Change**: > 50% change between consecutive periods
- **Statistical Significance**: Correlation-based significance scoring
- **Minimum Data Points**: Requires at least 2 data points for analysis

---

## Algorithm Parameters Reference

### Global Configuration Parameters

#### Clustering Parameters
```yaml
clustering:
  algorithm: "DBSCAN"           # Algorithm type
  eps: 0.3                     # Distance threshold
  min_samples: 5               # Minimum cluster size
  max_features: 1000           # TF-IDF feature limit
  feature_weights:
    title_similarity: 0.7      # Title weight
    temporal_proximity: 0.3    # Time weight
```

#### Activity Count Parameters
```yaml
rapid_minutes: 5               # Gap below which a start is rapid
session_gap_minutes: 30        # Gap above which a new session starts
```

#### Activity Change Parameters
```yaml
period_days: 30                # Length of each compared window
```

#### Trend Analysis Parameters
```yaml
trend_analysis:
  enabled: true                # Enable/disable analysis
  window_size: 7              # Analysis window (days)
  smoothing_factor: 0.3       # Trend smoothing
  seasonal_analysis: true     # Enable seasonal patterns
  change_threshold: 50.0      # Significant change threshold (%)
```

#### Performance Parameters
```yaml
performance:
  max_workers: 4              # Parallel processing workers
  max_memory_usage: "1GB"     # Memory limit
  parallel_processing: true    # Enable parallelization
  cache_enabled: true         # Enable result caching
  cache_size: "100MB"         # Cache memory limit
```

---

## Performance Considerations

### Computational Complexity

#### Algorithm Complexity Analysis
- **TF-IDF Vectorization**: O(n × m) where n=documents, m=vocabulary
- **DBSCAN Clustering**: O(n²) in worst case, O(n log n) with optimizations
- **Similarity Matrix**: O(n²) space and time complexity
- **Activity Counts**: O(n log n), dominated by sorting

#### Memory Usage Patterns
- **Small datasets (<1,000 videos)**: < 100MB memory usage
- **Medium datasets (1,000-10,000 videos)**: 100MB - 1GB memory usage
- **Large datasets (>10,000 videos)**: > 1GB memory usage

### Optimization Strategies

#### Memory Optimization
1. **Streaming Processing**: Process data in chunks for large datasets
2. **Sparse Matrices**: Use sparse matrix representations for TF-IDF
3. **Result Caching**: Cache intermediate calculations
4. **Garbage Collection**: Explicit memory cleanup in Python

#### Performance Optimization
1. **Parallel Processing**: Use multiprocessing for independent calculations
2. **Vectorized Operations**: Leverage NumPy/scikit-learn optimizations
3. **Algorithm Selection**: Choose appropriate algorithms based on data size
4. **Parameter Tuning**: Optimize parameters for specific use cases

#### Scalability Guidelines
- **< 1,000 videos**: All algorithms run efficiently with default parameters
- **1,000-10,000 videos**: Consider increasing eps parameter, enable caching
- **> 10,000 videos**: Use streaming processing, reduce feature dimensions
- **> 100,000 videos**: Consider approximate algorithms, distributed processing

---

## Future Algorithm Enhancements

### Planned Improvements
1. **Advanced Clustering**: Support for hierarchical and k-means clustering
2. **Deep Learning**: Neural network-based pattern recognition
3. **Anomaly Detection**: Isolation forests and one-class SVM
4. **Time Series Analysis**: ARIMA models for trend prediction
5. **Graph Analysis**: Network-based content relationship analysis

### Research Directions
1. **Federated Learning**: Privacy-preserving collaborative analysis
2. **Causal Inference**: Causal relationship detection in viewing patterns
3. **Multi-modal Analysis**: Integration with audio/visual content features
4. **Real-time Processing**: Streaming algorithm implementations

---

*Generated on 2025-01-27 for RabbitMirror v1.0.0*
