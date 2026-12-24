package com.campusrag.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.campusrag.dto.chat.ChatReq;
import com.campusrag.dto.rag.RagResponse;
import com.campusrag.entity.QaHistory;
import com.campusrag.exception.BusinessException;
import com.campusrag.mapper.QaHistoryMapper;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.List;

/**
 * 问答业务：调 Python RAG 服务 → 保存问答历史
 */
@Service
public class ChatService {

    private static final Logger log = LoggerFactory.getLogger(ChatService.class);

    private final RagService ragService;
    private final QaHistoryMapper qaHistoryMapper;
    private final ObjectMapper objectMapper;

    public ChatService(RagService ragService, QaHistoryMapper qaHistoryMapper, ObjectMapper objectMapper) {
        this.ragService = ragService;
        this.qaHistoryMapper = qaHistoryMapper;
        this.objectMapper = objectMapper;
    }

    /**
     * 提问：调 Python RAG 服务 → 落库 → 返回
     */
    public QaHistory chat(Long userId, String query, Integer topK, Double threshold) {
        if (query == null || query.trim().isEmpty()) {
            throw new BusinessException(400, "问题不能为空");
        }

        RagResponse resp = ragService.query(query.trim(), topK, threshold);

        QaHistory history = new QaHistory();
        history.setUserId(userId);
        history.setQuery(query.trim());
        history.setRewrittenQuery(resp.getRewrittenQuery());
        history.setAnswer(resp.getAnswer());
        history.setConfidence(resp.getConfidence());
        history.setShouldReject(Boolean.TRUE.equals(resp.getShouldReject()));
        history.setHallucinationRisk(Boolean.TRUE.equals(resp.getHallucinationRisk()));
        try {
            history.setCitations(objectMapper.writeValueAsString(resp.getCitations()));
            history.setRetrieved(objectMapper.writeValueAsString(resp.getRetrieved()));
        } catch (Exception e) {
            history.setCitations("[]");
            history.setRetrieved("[]");
        }
        qaHistoryMapper.insert(history);
        return history;
    }

    /** 当前用户的问答历史（按时间倒序） */
    public List<QaHistory> history(Long userId) {
        return qaHistoryMapper.selectList(
                new LambdaQueryWrapper<QaHistory>()
                        .eq(QaHistory::getUserId, userId)
                        .orderByDesc(QaHistory::getId));
    }

    /**
     * 流式提问：Python 的 SSE 原样透传给前端，结束后落库并补发一条 history 事件
     *
     * 为什么透传而不是解析后重组：
     *   流式的价值在于"边算边发"，中间任何缓存整段的动作都会把首字延迟拉回去。
     *   所以这里只做两件事：转发字节 + 累计文本，等 done 事件到了再解析落库。
     */
    public void chatStream(Long userId, ChatReq req, OutputStream out) throws IOException {
        if (req.getQuery() == null || req.getQuery().trim().isEmpty()) {
            throw new BusinessException(400, "问题不能为空");
        }
        String raw = ragService.streamQuery(req.getQuery().trim(), req.getTopK(), req.getThreshold(), out);

        JsonNode done = findEvent(raw, "done");
        if (done == null) {
            // 上游出错（Python 已发 error 事件）或连接中断：不落库，避免存半截答案
            log.warn("流式响应未收到 done 事件，跳过落库");
            return;
        }

        QaHistory history = new QaHistory();
        history.setUserId(userId);
        history.setQuery(req.getQuery().trim());
        history.setRewrittenQuery(textOf(done, "rewritten_query"));
        history.setAnswer(textOf(done, "answer"));
        history.setConfidence(done.path("confidence").asDouble());
        history.setShouldReject(done.path("should_reject").asBoolean(false));
        history.setHallucinationRisk(done.path("hallucination_risk").asBoolean(false));
        history.setCitations(done.path("citations").toString());
        history.setRetrieved(done.path("retrieved").toString());
        qaHistoryMapper.insert(history);

        // 补发 history 事件：前端拿到 id 才能高亮并刷新侧边栏
        String event = "data: {\"type\":\"history\",\"id\":" + history.getId() + "}\n\n";
        out.write(event.getBytes(StandardCharsets.UTF_8));
        out.flush();
    }

    /** 从累积的 SSE 文本里找出指定 type 的事件（取最后一个） */
    private JsonNode findEvent(String raw, String type) {
        JsonNode found = null;
        for (String line : raw.split("\n")) {
            String trimmed = line.trim();
            if (!trimmed.startsWith("data:")) {
                continue;
            }
            String json = trimmed.substring(5).trim();
            if (json.isEmpty()) {
                continue;
            }
            try {
                JsonNode node = objectMapper.readTree(json);
                if (type.equals(node.path("type").asText())) {
                    found = node;
                }
            } catch (Exception e) {
                log.warn("解析 SSE 事件失败：{}", json);
            }
        }
        return found;
    }

    private String textOf(JsonNode node, String field) {
        JsonNode v = node.path(field);
        return v.isMissingNode() || v.isNull() ? null : v.asText();
    }
}
