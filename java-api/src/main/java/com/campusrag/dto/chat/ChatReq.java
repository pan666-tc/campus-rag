package com.campusrag.dto.chat;

import jakarta.validation.constraints.NotBlank;
import lombok.Data;

@Data
public class ChatReq {

    @NotBlank(message = "问题不能为空")
    private String query;

    /** 取前几块，默认 5 */
    private Integer topK = 5;

    /** 拒答阈值（rerank_score），默认 0.95 */
    private Double threshold = 0.95;
}
