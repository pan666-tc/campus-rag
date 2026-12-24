package com.campusrag.entity;

import com.baomidou.mybatisplus.annotation.IdType;
import com.baomidou.mybatisplus.annotation.TableId;
import com.baomidou.mybatisplus.annotation.TableName;
import lombok.Data;

import java.time.LocalDateTime;

@Data
@TableName("qa_history")
public class QaHistory {

    @TableId(type = IdType.AUTO)
    private Long id;
    private Long userId;
    private String query;
    /** 规则版 Query Rewrite 后实际用于检索的问法（未改写时为 null 或等于 query） */
    private String rewrittenQuery;
    private String answer;
    /** JSON 数组：引用列表 */
    private String citations;
    /** JSON 数组：检索到的块 */
    private String retrieved;
    private Double confidence;
    private Boolean shouldReject;
    private Boolean hallucinationRisk;
    private LocalDateTime createdAt;
}
