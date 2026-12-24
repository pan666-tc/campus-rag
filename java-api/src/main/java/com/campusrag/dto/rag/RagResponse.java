package com.campusrag.dto.rag;

import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.Data;

import java.util.List;

/**
 * Python /api/rag/query 的响应体（字段对齐 Python 返回值）
 */
@Data
public class RagResponse {

    private String query;

    /** 规则版 Query Rewrite 后实际用于检索的问法（未改写时等于 query） */
    @JsonProperty("rewritten_query")
    private String rewrittenQuery;

    private String answer;

    @JsonProperty("citations")
    private List<Citation> citations;

    /** 置信度：rerank_score top-1（阈值 0.95） */
    private Double confidence;

    @JsonProperty("should_reject")
    private Boolean shouldReject;

    @JsonProperty("hallucination_risk")
    private Boolean hallucinationRisk;

    private List<Retrieved> retrieved;

    @Data
    public static class Citation {
        @JsonProperty("ref_idx")
        private Integer refIdx;
        @JsonProperty("chunk_id")
        private String chunkId;
        private String title;
        private String publisher;
        private String source;
    }

    @Data
    public static class Retrieved {
        @JsonProperty("chunk_id")
        private String chunkId;
        @JsonProperty("doc_id")
        private String docId;
        private String title;
        private String publisher;
        @JsonProperty("publish_time")
        private String publishTime;
        private String source;
        @JsonProperty("content_snippet")
        private String contentSnippet;
        @JsonProperty("vector_score")
        private Double vectorScore;
        @JsonProperty("rerank_score")
        private Double rerankScore;
    }
}
