package com.campusrag.dto.rag;

import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.Data;

/**
 * 调 Python /api/rag/query 的请求体
 */
@Data
public class RagQueryReq {

    private String query;

    /** Python 侧字段名是 top_k，必须显式映射，否则会被忽略而永远用默认 5 */
    @JsonProperty("top_k")
    private Integer topK = 5;

    private Double threshold = 0.95;

    public RagQueryReq() {
    }

    public RagQueryReq(String query, Integer topK, Double threshold) {
        this.query = query;
        this.topK = topK;
        this.threshold = threshold;
    }
}
