package com.campusrag.controller;

import com.campusrag.dto.chat.ChatReq;
import com.campusrag.entity.QaHistory;
import com.campusrag.result.result;
import com.campusrag.security.CurrentUser;
import com.campusrag.service.ChatService;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.validation.Valid;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.servlet.mvc.method.annotation.StreamingResponseBody;

import java.util.List;

/**
 * 问答接口
 */
@RestController
@RequestMapping("/api/chat")
public class ChatController {

    private final ChatService chatService;

    public ChatController(ChatService chatService) {
        this.chatService = chatService;
    }

    /**
     * 提问：调 Python RAG 服务，返回答案 + 引用 + 置信度
     */
    @PostMapping
    public result<QaHistory> chat(@Valid @RequestBody ChatReq req) {
        Long userId = CurrentUser.id();
        return result.success(chatService.chat(userId, req.getQuery(), req.getTopK(), req.getThreshold()));
    }

    /**
     * 流式提问（SSE）：边生成边把答案推给前端，避免长时间白屏
     *
     * 用户 id 必须在返回 StreamingResponseBody 之前取好——
     * 流式写出发生在另一个线程，那时 SecurityContext 已经不在当前线程上了。
     */
    @PostMapping(value = "/stream", produces = "text/event-stream;charset=UTF-8")
    public StreamingResponseBody chatStream(@Valid @RequestBody ChatReq req, HttpServletResponse response) {
        // 显式设置：异步写出前响应会被提前提交，靠 produces 有时来不及生效
        response.setContentType("text/event-stream;charset=UTF-8");
        response.setCharacterEncoding("UTF-8");
        response.setHeader("Cache-Control", "no-cache");
        response.setHeader("X-Accel-Buffering", "no");
        Long userId = CurrentUser.id();
        return outputStream -> chatService.chatStream(userId, req, outputStream);
    }

    /**
     * 当前用户的问答历史
     */
    @GetMapping("/history")
    public result<List<QaHistory>> history() {
        Long userId = CurrentUser.id();
        return result.success(chatService.history(userId));
    }
}
